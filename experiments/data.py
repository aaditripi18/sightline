"""Pages to word images, on several cores."""
import hashlib
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from sightline import crops, model as net, pdf
from sightline.scan import rule_flags

from . import docs

WORKERS = 6


def page_job(job):
    style, split, index = job
    blob = docs.make(style, split, index)
    rows = []
    for image, size, words in pdf.read(blob):
        for w in words:
            rows.append((w.text, docs.in_block(w), rule_flags(w, size), crops.pixels_u8(image, w.box, size[1], pdf.SCALE)))
    return style, hashlib.sha256(blob).hexdigest(), rows


def pages(styles, split, count, start=0):
    jobs = [(s, split, i) for s in styles for i in range(start, start + count)]
    with ProcessPoolExecutor(WORKERS) as pool:
        return list(pool.map(page_job, jobs, chunksize=8))


def pairs(rows):
    return np.stack([np.stack([r[3].astype(np.float32) / 255, crops.reference(r[0])]) for r in rows])


def probabilities(model, rows, chunk=1024):
    """Visibility per word, a chunk at a time so memory stays small."""
    return np.concatenate([net.visible_probability(model, pairs(rows[i:i + chunk])) for i in range(0, len(rows), chunk)])
