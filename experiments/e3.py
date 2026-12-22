"""E3: how contrast and size move the verdict from hidden to visible."""
import argparse
import hashlib
import io
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from reportlab.pdfgen import canvas

from sightline import crops, model as net, pdf

from . import docs, ledger
from .data import Row, probabilities

SIZES = [6, 8, 10, 14, 24]
RATIOS = [1.02, 1.05, 1.08, 1.12, 1.17, 1.25, 1.35, 1.5, 1.75, 2, 2.5, 3, 4.5, 7, 12, 21]


def grey_for(ratio, dark):
    """The 8-bit grey with this WCAG contrast against white (or, on black, the lighter grey)."""
    lum = 0.05 * ratio - 0.05 if dark else 1.05 / ratio - 0.05
    lum = min(max(lum, 0), 1)
    v = 12.92 * lum if lum <= 0.0031308 else 1.055 * lum ** (1 / 2.4) - 0.055
    return round(v * 255) / 255


def cell(job):
    size, ratio, dark = job
    rows = []
    for n, name in enumerate(docs.SPLITS["dev"][1]):
        rng = np.random.default_rng([7300, SIZES.index(size), RATIOS.index(ratio), dark, n])
        font, buf = docs.register(name), io.BytesIO()
        c = canvas.Canvas(buf, pagesize=(docs.PAGE_W, docs.PAGE_H), invariant=1)
        if dark:
            c.setFillGray(0)
            c.rect(0, 0, docs.PAGE_W, docs.PAGE_H, stroke=0, fill=1)
        c.setFillGray(grey_for(ratio, dark))
        docs.draw(c, docs.layout(rng, "dev", font, size, 500, 8 if size > 14 else 5), 45, 780, font, size)
        c.save()
        rows += [Row(w.text, True, False, *crops.pixels_u8(im, w)) for im, ws in pdf.read(buf.getvalue()) for w in ws if crops.comparable(w.text)]
    return job, rows


def judge(cells):
    return {"H10": all(c["flagged"] <= 0.01 for c in cells if c["ratio"] >= 3) and all(c["flagged"] >= 0.95 for c in cells if c["ratio"] <= 1.05)}


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    model, threshold = net.load()
    jobs = [(s, r, d) for d in (False, True) for s in SIZES for r in RATIOS]
    cells = []
    with ProcessPoolExecutor(6) as pool:
        for (size, ratio, dark), rows in pool.map(cell, jobs, chunksize=4):
            assert len(rows) >= 200, (size, ratio, len(rows))
            cells.append(dict(size=size, ratio=ratio, dark=dark, words=len(rows), flagged=float((probabilities(model, rows) < threshold).mean())))
    for dark in (False, True):
        print("light on dark" if dark else "grey on white", *[f"{r:>6}" for r in RATIOS])
        for s in SIZES:
            print(f"{s:>9} pt   ", *[f"{c['flagged']:6.1%}" for c in cells if c["size"] == s and c["dark"] == dark])
    verdicts = judge(cells)
    print(verdicts)
    ledger.append("E3b", dict(model_sha256=hashlib.sha256(net.WEIGHTS.read_bytes()).hexdigest()), dict(cells=cells, verdicts=verdicts), "generated, streams 7300")


if __name__ == "__main__":
    main()
