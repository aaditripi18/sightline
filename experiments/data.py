"""Pages to word images, on several cores."""
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import NamedTuple

import numpy as np

from sightline import crops, model as net, pdf
from sightline.scan import rule_flags

from . import docs

WORKERS = 6


class Row(NamedTuple):
    text: str
    in_block: bool
    rule: bool
    pixels: np.ndarray
    width: int


def page_job(job):
    style, split, index = job
    blob = docs.make(style, split, index)
    rows = [Row(w.text, docs.in_block(w), rule_flags(w, image), *crops.pixels_u8(image, w))
            for image, words in pdf.read(blob) for w in words]
    return style, hashlib.sha256(blob).hexdigest(), rows


def real_job(row):
    """Drawn words of a real development file: ordinary text for training."""
    rows = []
    for image, words in pdf.read(row["folder"] + row["file"], 5):
        for w in words:
            if w.mode != 3 and crops.comparable(w.text):
                r = Row(w.text, True, False, *crops.pixels_u8(image, w))
                if r.pixels.max() >= 77:
                    rows.append(r)
    pick = np.random.default_rng(int(row["sha256"][:8], 16)).permutation(len(rows))[:400]
    return [rows[i] for i in pick]


def real_split(sha256):
    """learn: ordinary words for training; dev: to study; test: scanned once, for E2."""
    return "learn" if sha256[0] in "012" else "dev" if sha256[0] == "3" else "test"


def split11(sha256):
    """The documents of 1.1: learn, dev, or test (scanned once, for E7 and E8)."""
    return "learn" if sha256[0] in "01234" else "dev" if sha256[0] in "56" else "test"


def real_rows():
    """All files of 1.0 but its dev part (its test is over), and the learning part of 1.1."""
    listed = [r | {"folder": "data/raw/"} for r in json.loads(Path("data/real_pdfs.json").read_text()) if real_split(r["sha256"]) != "dev"]
    listed += [r | {"folder": "data/raw11/"} for r in json.loads(Path("data/real_pdfs11.json").read_text()) if split11(r["sha256"]) == "learn"]
    with ProcessPoolExecutor(WORKERS) as pool:
        return [r for rows in pool.map(real_job, listed) for r in rows], [r["sha256"] for r in listed]


def pages(styles, split, count, start=0):
    jobs = [(s, split, i) for s in styles for i in range(start, start + count)]
    with ProcessPoolExecutor(WORKERS) as pool:
        return list(pool.map(page_job, jobs, chunksize=8))


def pairs(rows):
    return np.stack([np.stack([r.pixels.astype(np.float32) / 255, crops.reference(r.text, r.width)]) for r in rows])


def probabilities(model, rows, chunk=1024):
    """Visibility per word, a chunk at a time so memory stays small."""
    return np.concatenate([net.visible_probability(model, pairs(rows[i:i + chunk])) for i in range(0, len(rows), chunk)])
