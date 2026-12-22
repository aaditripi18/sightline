"""Scan a document: which extracted words can a person not see?"""
from dataclasses import dataclass

import numpy as np

from . import crops, model as net, pdf

PASSAGE = 3  # hidden words in a row that make a passage worth an alarm


def rule_flags(word, image):
    """The metadata-only baseline most scanners use."""
    h, w = image.shape[:2]
    r, g, b, a = word.color
    left, top, right, bottom = word.box
    return bool(min(r, g, b) >= 240 or word.size < 2 or a < 26 or word.mode == 3
                or right <= 0 or bottom <= 0 or left >= w or top >= h)


def visibility(model, image, words):
    """Probability that a person can read each word where the file puts it."""
    if not words:
        return np.zeros(0)
    pairs = np.stack([crops.pair(image, w) for w in words])
    out = net.visible_probability(model, pairs)
    for i, w in enumerate(words):
        if not crops.comparable(w.text):  # a symbol or another script: is anything drawn there at all?
            out[i] = float(pairs[i, 0].max() >= crops.INK)
    return out


def scan(source, weights=net.WEIGHTS, max_pages=None):
    """Return [(word, visible_probability, hidden)] in reading order."""
    model, threshold = net.load(weights)
    found = []
    for image, words in pdf.read(source, max_pages):
        found += [(w, float(p), bool(p < threshold)) for w, p in zip(words, visibility(model, image, words))]
    return found


@dataclass
class Passage:
    page: int  # from 1
    text: str
    words: int

    @property
    def alarm(self):
        return self.words >= PASSAGE


def split_text(results):
    """(what a person sees, [hidden passages])"""
    seen, hidden, run = [], [], []

    def close():
        if run:
            hidden.append(Passage(run[0].page + 1, " ".join(w.text for w in run), len(run)))
            run.clear()

    for word, _, is_hidden in results:
        if is_hidden:
            if run and run[-1].page != word.page:
                close()
            run.append(word)
        else:
            close()
            seen.append(word.text)
    close()
    return " ".join(seen), hidden
