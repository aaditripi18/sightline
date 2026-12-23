"""Old scans: the invisible text layer often sits a little off the print. Find the printed word next to the claimed place.

The places are chosen by ink alone, never by what the text claims, so a false word gets no spot that suits it.
"""
from dataclasses import replace

import numpy as np

from . import crops

GAPS = (0.17, 0.32)  # space between words, in frame heights: ordinary print, and typewriters
LINES = 2  # printed lines looked at, nearest first


def _runs(on, gap):
    """[(start, end)] of the stretches of `on` that are more than `gap` apart."""
    i = np.flatnonzero(on)
    if not len(i):
        return []
    cut = np.flatnonzero(np.diff(i) > gap + 1)
    return list(zip(np.r_[i[0], i[cut + 1]], np.r_[i[cut], i[-1]] + 1))


def places(image, word):
    """Up to four copies of the word, each framed on a printed word near the claimed place."""
    x0, y0, x1, y1 = word.box
    h, out = y1 - y0, []
    if word.angle or h < 6:
        return out
    height, width = image.shape[:2]
    left, right = int(max(x0 - 2.5 * h, 0)), int(min(x1 + 2.5 * h, width))
    top, bottom = int(max(y0 - 0.9 * h, 0)), int(min(y1 + 0.9 * h, height))
    if right - left < 4 or bottom - top < 4 or (right - left) * (bottom - top) > 4e6:
        return out
    area = image[top:bottom, left:right].astype(np.float32)
    dark = np.abs(area - np.median(area.reshape(-1, 3), axis=0)).max(axis=2)
    if dark.max() < 40:
        return out
    ink = dark > 0.4 * dark.max()
    a, b = x0 - left, x1 - left
    lo, hi = max(int(a - 0.5 * h), 0), int(b + 0.5 * h)
    if min(b, right - left) - max(a, 0) < 2:
        return out
    ink[ink[:, lo:hi].mean(axis=1) > 0.85] = False  # a ruled line is not a letter
    lines = [r for r in _runs(ink[:, lo:hi].any(axis=1), max(1, 0.04 * h)) if r[1] - r[0] >= 0.2 * h]
    middle = y0 + 0.52 * h - top
    for t, u in sorted(lines, key=lambda r: abs((r[0] + r[1]) / 2 - middle))[:LINES]:
        for gap in GAPS:
            s, e = max(_runs(ink[t:u].any(axis=0), gap * h), key=lambda r: (min(r[1], b) - max(r[0], a)) / (max(r[1], b) - min(r[0], a)))
            rows = np.flatnonzero(ink[t:u, s:e].any(axis=1))
            y, tall, wide = t + rows[0], rows[-1] + 1 - rows[0], e - s
            columns = int(np.clip(round(crops.H * wide / tall), 4, crops.W))
            drawn = crops.reference(word.text, columns) > 0.4
            if not drawn.any():
                continue
            r, c = np.flatnonzero(drawn.any(axis=1)), np.flatnonzero(drawn.any(axis=0))
            fh, fw = tall * crops.H / (r[-1] + 1 - r[0]), wide * columns / (c[-1] + 1 - c[0])
            if not 0.4 * h < fh < 2 * h or fw > 2.5 * (x1 - x0) + h:
                continue
            nx, ny = left + s - c[0] / columns * fw, top + y - r[0] / crops.H * fh
            place = replace(word, box=(float(nx), float(ny), float(nx + fw), float(ny + fh)))
            if place not in out:
                out.append(place)
    return out
