"""Read words, their positions and the rendered page from a PDF (via PDFium)."""
import ctypes
import itertools
import logging
import math
import re
from dataclasses import dataclass
from typing import NamedTuple

import numpy as np
import pypdfium2 as pdfium
import pypdfium2.raw as raw

LEADERS = re.compile(r"([._\-\u00b7\u2026])\1{3,}")  # rows of dots, as in a table of contents
SCALE = 2.0  # 144 dpi: a page viewed at 200%
ASCENT, DESCENT = 0.95, 0.25  # the frame of a word, in font sizes above and below the baseline (as in crops.reference)
MAX_SIDE = 4000  # pixels; larger pages (posters, plans) are rendered at a lower scale


@dataclass
class Word:
    text: str
    box: tuple  # left, top, right, bottom in image pixels, before turning by `angle`
    page: int
    size: float  # points, as drawn
    color: tuple  # r, g, b, a
    mode: int
    angle: float = 0.0  # clockwise turn of the baseline on the image, in degrees, about the box's top left
    source: str = ""  # the stored text, where it differs from the drawn text
    joined: bool = False  # follows the previous word without a space


class Char(NamedTuple):
    ch: str
    index: int
    turn: float
    box: tuple  # left, bottom, right, top in page points
    at: tuple  # origin on the baseline
    size: float
    ink: float  # height of the drawn shape


def _char_style(page, i):
    c = [ctypes.c_uint() for _ in range(4)]
    ok = raw.FPDFText_GetFillColor(page, i, *c)
    obj = raw.FPDFText_GetTextObject(page, i)
    return tuple(x.value for x in c) if ok else (0, 0, 0, 255), raw.FPDFTextObj_GetTextRenderMode(obj) if obj else 0


def _size(page, i):
    size, m = raw.FPDFText_GetFontSize(page, i), raw.FS_MATRIX()
    if raw.FPDFText_GetMatrix(page, i, m):
        size *= math.hypot(m.c, m.d)
    return size


def _to_pixels(page, width, height):
    """Page points to image pixels, as an affine map: covers page rotation and crop boxes."""
    def corner(x, y):
        a, b = ctypes.c_int(), ctypes.c_int()
        # A large virtual device keeps the integer rounding far below a pixel.
        raw.FPDF_PageToDevice(page.raw, 0, 0, width * 64, height * 64, 0, x, y, a, b)
        return np.array([a.value, b.value]) / 64
    o, u, v = corner(0, 0), corner(1000, 0), corner(0, 1000)
    m = np.column_stack([(u - o) / 1000, (v - o) / 1000])
    return lambda x, y: m @ (x, y) + o


def _origin(textpage, i):
    x, y = ctypes.c_double(), ctypes.c_double()
    raw.FPDFText_GetCharOrigin(textpage.raw, i, x, y)
    return x.value, y.value


def _baseline_box(chars):
    """left, bottom, right, top around the letters, set from baseline and size so every font is framed alike."""
    boxes, size = np.array([c.box for c in chars]), chars[0].size
    left, right = boxes[:, 0].min(), boxes[:, 2].max()
    tall = max((c.ink for c in chars if c.ch.isalnum()), default=0)
    if tall and not 0.25 * size < tall < 1.15 * size:  # the stated size is not the drawn size: trust the font's box
        return left, boxes[:, 1].min(), right, boxes[:, 3].max()
    base = float(np.median([c.at[1] for c in chars]))
    return left, base - DESCENT * size, right, base + ASCENT * size


def words_of(textpage, page_no, to_pixels):
    """Group the characters PDFium extracts into words, keeping hidden ones.

    A word is cut where the size or the baseline changes (superscripts, formulas); the later part is marked `joined`.
    """
    out, chars = [], []
    ox, ux = to_pixels(0, 0), to_pixels(1, 0)
    page_turn = math.degrees(math.atan2(ux[1] - ox[1], ux[0] - ox[0]))
    zoom = math.hypot(*(ux - ox))
    joined = False

    def flush():
        nonlocal joined
        whole = list(chars)
        chars.clear()
        cuts = {0, len(whole)}.union(*(m.span() for m in LEADERS.finditer("".join(c.ch for c in whole))))
        for a, b in itertools.pairwise(sorted(cuts)):
            emit(whole[a:b])
            joined = True

    def emit(chars):
        if not chars:
            return
        first, last = chars[0], chars[-1]
        color, mode = _char_style(textpage.raw, first.index)
        text, turn, size = "".join(c.ch for c in chars), first.turn, first.size
        if turn == 0:
            x0, y0, x1, y1 = _baseline_box(chars)
            corner = to_pixels(x0, y1)
        else:  # a turned baseline: PDFium's boxes are upright, so build one from the letter origins
            a, b = np.array(first.at), np.array(last.at)
            along = np.array([math.cos(math.radians(-turn)), math.sin(math.radians(-turn))])  # page y points up
            up = np.array([-along[1], along[0]])
            g = last.box
            tail = min(abs((g[2] - g[0]) * along[0]) + abs((g[3] - g[1]) * along[1]), size)
            x0, x1, y0, y1 = 0, max(float((b - a) @ along), 0) + tail, 0, (ASCENT + DESCENT) * size
            corner = to_pixels(*(a + up * ASCENT * size))
        box = (*corner, corner[0] + (x1 - x0) * zoom, corner[1] + (y1 - y0) * zoom)
        out.append(Word(text, box, page_no, size, color, mode, page_turn + turn, joined=joined))

    for i in range(textpage.count_chars()):
        code = raw.FPDFText_GetUnicode(textpage.raw, i)
        ch = chr(code) if code < 0x110000 and not 0xD800 <= code < 0xE000 else "\ufffd"
        if ch.isspace() or ord(ch) < 32 or raw.FPDFText_IsGenerated(textpage.raw, i) == 1:
            flush()
            joined = False
            continue
        turn = math.degrees(raw.FPDFText_GetCharAngle(textpage.raw, i)) % 360
        turn = 0.0 if min(turn, 360 - turn) < 2 else turn
        tight = textpage.get_charbox(i)
        c = Char(ch, i, turn, textpage.get_charbox(i, loose=True), _origin(textpage, i), max(_size(textpage.raw, i), 0.01), tight[3] - tight[1])
        if chars:
            last, h = chars[-1], max(c.size, chars[-1].size)
            along = (math.cos(math.radians(-turn)), math.sin(math.radians(-turn)))
            dx, dy = c.at[0] - last.at[0], c.at[1] - last.at[1]
            step, rise = dx * along[0] + dy * along[1], abs(-dx * along[1] + dy * along[0])
            gap = c.box[0] - last.box[2] if turn == 0 else step - 1.1 * h
            if abs(turn - last.turn) > 1 or rise > 0.9 * h or gap > 0.6 * h or step < -h:
                flush()
                joined = False
            elif rise > 0.1 * h or min(c.size, last.size) < 0.87 * h:
                flush()
                joined = True
        chars.append(c)
    flush()
    return out


def render(page):
    scale = min(SCALE, MAX_SIDE / max(page.get_size()))
    return np.asarray(page.render(scale=scale, may_draw_forms=True).to_pil().convert("RGB"))


def read(source, max_pages=None):
    """Yield (image, words) for each page of a path or bytes."""
    doc = pdfium.PdfDocument(source)
    try:
        logging.getLogger("pypdfium2").setLevel(logging.ERROR)  # XFA forms are drawn from their fallback; no warning needed
        doc.init_forms()
        for n in range(min(len(doc), max_pages or len(doc))):
            page = doc[n]
            text = page.get_textpage()
            image = render(page)
            yield image, words_of(text, n, _to_pixels(page, image.shape[1], image.shape[0]))
            text.close()
            page.close()
    finally:
        doc.close()
