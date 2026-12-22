"""Read words, their positions and the rendered page from a PDF (via PDFium)."""
import ctypes
import math
from dataclasses import dataclass

import numpy as np
import pypdfium2 as pdfium
import pypdfium2.raw as raw

SCALE = 2.0  # 144 dpi: a page viewed at 200%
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


def _char_style(page, i):
    c = [ctypes.c_uint() for _ in range(4)]
    ok = raw.FPDFText_GetFillColor(page, i, *c)
    color = tuple(x.value for x in c) if ok else (0, 0, 0, 255)
    obj = raw.FPDFText_GetTextObject(page, i)
    mode = raw.FPDFTextObj_GetTextRenderMode(obj) if obj else 0
    return raw.FPDFText_GetFontSize(page, i), color, mode


def _effective_size(page, i, size):
    m = raw.FS_MATRIX()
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


def words_of(textpage, page_no, to_pixels):
    """Group the characters PDFium extracts into words, keeping hidden ones."""
    out, chars = [], []
    ox, ux = to_pixels(0, 0), to_pixels(1, 0)
    page_turn = math.degrees(math.atan2(ux[1] - ox[1], ux[0] - ox[0]))
    zoom = math.hypot(*(ux - ox))

    def flush():
        if not chars:
            return
        first = chars[0]
        size, color, mode = _char_style(textpage.raw, first[2])
        size = _effective_size(textpage.raw, first[2], size)
        text, turn = "".join(c[0] for c in chars), first[3]
        if turn == 0:
            boxes = np.array([c[1] for c in chars])
            x0, y0, x1, y1 = boxes[:, 0].min(), boxes[:, 1].min(), boxes[:, 2].max(), boxes[:, 3].max()
            if page_turn == 0:
                a, b = to_pixels(x0, y1), to_pixels(x1, y0)
                out.append(Word(text, (*a, *b), page_no, size, color, mode))
            else:
                corner = to_pixels(x0, y1)
                out.append(Word(text, (*corner, corner[0] + (x1 - x0) * zoom, corner[1] + (y1 - y0) * zoom),
                                page_no, size, color, mode, page_turn))
        else:  # a turned baseline: PDFium's boxes are upright, so build one from the letter origins
            a, b = np.array(first[4]), np.array(chars[-1][4])
            along = np.array([math.cos(math.radians(-turn)), math.sin(math.radians(-turn))])  # page y points up
            up = np.array([-along[1], along[0]])
            glyph = chars[-1][1]
            last = min(abs((glyph[2] - glyph[0]) * along[0]) + abs((glyph[3] - glyph[1]) * along[1]), size)
            length = max(float((b - a) @ along), 0) + last
            corner = to_pixels(*(a + up * 0.93 * size))
            out.append(Word(text, (*corner, corner[0] + length * zoom, corner[1] + 1.17 * size * zoom),
                            page_no, size, color, mode, page_turn + turn))
        chars.clear()

    for i in range(textpage.count_chars()):
        code = raw.FPDFText_GetUnicode(textpage.raw, i)
        ch = chr(code) if code < 0x110000 and not 0xD800 <= code < 0xE000 else "\ufffd"
        if ch.isspace() or ord(ch) < 32 or raw.FPDFText_IsGenerated(textpage.raw, i) == 1:
            flush()
            continue
        turn = math.degrees(raw.FPDFText_GetCharAngle(textpage.raw, i)) % 360
        turn = 0.0 if min(turn, 360 - turn) < 2 else turn
        # The loose box is the full line height, so 'a' and 'l' are framed alike.
        box, origin = textpage.get_charbox(i, loose=True), _origin(textpage, i)
        if chars:
            last = chars[-1]
            if abs(turn - last[3]) > 1:
                flush()
            elif turn == 0:
                height = max(last[1][3] - last[1][1], 0.1)
                if (abs(box[1] - last[1][1]) > 0.5 * height or box[0] - last[1][2] > 0.6 * height
                        or box[0] < last[1][0] - height):
                    flush()
            else:
                height = max(_effective_size(textpage.raw, i, raw.FPDFText_GetFontSize(textpage.raw, i)), 0.1)
                step = np.subtract(origin, last[4])
                along = np.array([math.cos(math.radians(-turn)), math.sin(math.radians(-turn))])
                if abs(step @ np.array([-along[1], along[0]])) > 0.5 * height or not -height < step @ along < 1.6 * height:
                    flush()
        chars.append((ch, box, i, turn, origin))
    flush()
    return out


def render(page):
    scale = min(SCALE, MAX_SIDE / max(page.get_size()))
    return np.asarray(page.render(scale=scale, may_draw_forms=True).to_pil().convert("RGB"))


def read(source, max_pages=None):
    """Yield (image, words) for each page of a path or bytes."""
    doc = pdfium.PdfDocument(source)
    try:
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
