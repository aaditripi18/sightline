"""Scan a document: which extracted words can a person not see?"""
import unicodedata
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from . import crops, docx, model as net, pdf, snap, web

PASSAGE, LETTERS = 3, 10  # hidden words in a row, and letters or digits in them, that make a passage worth an alarm
WIDER = (1.15, 1.25, 1.35)
SURE = 0.05  # in the invisible layer of a scan, only words below this count towards an alarm: its text is often misread
LARGE = 24  # pixels: only a word with a frame at least this high is looked for under other print
SMALLEST = 4.8  # pixels: a frame this low (type under 2 points at 144 dpi) has no legible letters


def rule_flags(word, image):
    """The metadata-only baseline most scanners use."""
    h, w = image.shape[:2]
    r, g, b, a = word.color
    left, top, right, bottom = word.box
    return bool(min(r, g, b) >= 240 or word.size < 2 or a < 26 or word.mode == 3
                or right <= 0 or bottom <= 0 or left >= w or top >= h)


def visibility(model, image, words):
    """Probability that a person can read each word where the file puts it.

    The invisible text layer of a scan is often narrower than the printed words. A word of such a layer
    that does not match is looked at again in wider frames, then on the printed words next to it.
    """
    out = _visibility(model, image, words)
    again = [i for i, w in enumerate(words) if w.mode == 3 and out[i] < 0.5 and crops.comparable(w.text)]
    for k in WIDER if again else ():
        wide = [replace(words[i], box=(*words[i].box[:2], words[i].box[0] + k * (words[i].box[2] - words[i].box[0]), words[i].box[3])) for i in again]
        out[again] = np.maximum(out[again], _visibility(model, image, wide))
    near = [(i, place) for i in again if out[i] < 0.5 for place in snap.places(image, words[i])]
    if near:
        np.maximum.at(out, [i for i, _ in near], _visibility(model, image, [place for _, place in near]))
    return out


def _visibility(model, image, words):
    if not words:
        return np.zeros(0)
    pairs = np.stack([crops.pair(image, w) for w in words])
    out = net.visible_probability(model, pairs)
    small = [i for i, w in enumerate(words) if out[i] < 0.5 and any(unicodedata.category(c) == "Ll" for c in w.text) and crops.comparable(w.text)]
    if small:
        out[small] = np.maximum(out[small], net.visible_probability(model, np.stack([crops.pair(image, words[i], True) for i in small])))
    under = [i for i, w in enumerate(words) if out[i] < 0.5 and w.mode != 3 and w.box[3] - w.box[1] >= LARGE and crops.comparable(w.text)]
    if under:  # a watermark with print running over it
        out[under] = np.maximum(out[under], net.visible_probability(model, np.stack([crops.pair(image, words[i], under=True) for i in under])))
    for i, w in enumerate(words):
        if not crops.comparable(w.text):  # a symbol or another script: is anything drawn there at all?
            out[i] = float(pairs[i, 0].max() >= crops.INK)
        elif w.box[3] - w.box[1] < SMALLEST:
            out[i] = 0
    return out


def scan(source, weights=net.WEIGHTS, max_pages=None):
    """Return [(word, visible_probability, hidden)] in reading order, for a PDF, HTML or Word file."""
    kind = Path(source).suffix.lower() if isinstance(source, (str, Path)) else ".pdf"
    model, threshold = net.load(weights)
    found = []
    if kind in (".html", ".htm"):
        for image, words, order in web.read(source):
            probs = np.zeros(len(words)) if image is None else visibility(model, image, words)
            found += [(i, (w, float(p), bool(p < threshold))) for i, w, p in zip(order, words, probs)]
        return [r for _, r in sorted(found, key=lambda x: x[0])]
    if kind == ".docx":
        read = docx.read(source, lambda path: scan(path, weights, max_pages))
        return [(pdf.Word(t, (0, 0, 0, 0), 0, 0, (0, 0, 0, 255), 0), float(not gone), gone) for t, gone in read]
    for image, words in pdf.read(source, max_pages):
        found += [(w, float(p), bool(p < threshold)) for w, p in zip(words, visibility(model, image, words))]
    return found


def _join(words):
    return "".join(("" if w.joined or i == 0 else " ") + (w.source or w.text) for i, w in enumerate(words))


@dataclass
class Passage:
    page: int  # from 1
    text: str
    words: int  # that count towards an alarm

    @property
    def alarm(self):
        return self.words >= PASSAGE and sum(c.isalnum() for c in self.text) >= LETTERS


def split_text(results):
    """(what a person sees, [hidden passages])"""
    seen, hidden, run, chance = [], [], [], []

    def close():
        if run:
            sure = [w for w, p in zip(run, chance) if w.mode != 3 or p < SURE]
            hidden.append(Passage(run[0].page + 1, _join(run), sum(not w.joined or i == 0 for i, w in enumerate(sure))))
            run.clear()
            chance.clear()

    for word, p, is_hidden in results:
        if is_hidden:
            if run and run[-1].page != word.page:
                close()
            run.append(word)
            chance.append(p)
        else:
            close()
            seen.append(word)
    close()
    return _join(seen), hidden
