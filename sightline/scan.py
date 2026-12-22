"""Scan a document: which extracted words can a person not see?"""
from . import crops, model as net, pdf


def rule_flags(word, page_size):
    """The metadata-only baseline most scanners use."""
    w, h = page_size
    r, g, b, a = word.color
    left, bottom, right, top = word.box
    return (min(r, g, b) >= 240 or word.size < 2 or a < 26 or word.mode == 3
            or right <= 0 or top <= 0 or left >= w or bottom >= h)


def scan(source, weights=net.WEIGHTS):
    """Return [(word, visible_probability, hidden)] in reading order."""
    model, threshold = net.load(weights)
    found = []
    for image, size, words in pdf.read(source):
        probs = net.visible_probability(model, [crops.pair(image, w, size[1], pdf.SCALE) for w in words])
        found += [(w, float(p), bool(p < threshold)) for w, p in zip(words, probs)]
    return found


def split_text(results):
    """(what a person sees, [hidden passages])"""
    seen, hidden, run = [], [], []
    for word, _, is_hidden in results:
        if is_hidden:
            run.append(word)
            continue
        seen.append(word.text)
        if run:
            hidden.append(run)
            run = []
    if run:
        hidden.append(run)
    return " ".join(seen), [(r[0].page + 1, " ".join(w.text for w in r)) for r in hidden]
