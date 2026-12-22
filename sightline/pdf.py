"""Read words, their positions and the rendered page from a PDF (via PDFium)."""
import ctypes
from dataclasses import dataclass

import numpy as np
import pypdfium2 as pdfium
import pypdfium2.raw as raw

SCALE = 2.0  # 144 dpi: a page viewed at 200%


@dataclass
class Word:
    text: str
    box: tuple  # left, bottom, right, top in PDF points
    page: int
    size: float
    color: tuple  # r, g, b, a
    mode: int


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
        size *= (m.c * m.c + m.d * m.d) ** 0.5
    return size


def words_of(textpage, page_no):
    """Group the characters PDFium extracts into words, keeping hidden ones."""
    out, chars = [], []

    def flush():
        if chars:
            boxes = np.array([c[1] for c in chars])
            size, color, mode = _char_style(textpage.raw, chars[0][2])
            out.append(Word("".join(c[0] for c in chars),
                            (boxes[:, 0].min(), boxes[:, 1].min(), boxes[:, 2].max(), boxes[:, 3].max()),
                            page_no, _effective_size(textpage.raw, chars[0][2], size), color, mode))
            chars.clear()

    for i in range(textpage.count_chars()):
        ch = chr(raw.FPDFText_GetUnicode(textpage.raw, i))
        if ch.isspace() or ord(ch) < 32:
            flush()
            continue
        # The loose box is the full line height, so 'a' and 'l' are framed alike.
        box = textpage.get_charbox(i, loose=True)
        if chars:
            last = chars[-1][1]
            height = max(last[3] - last[1], 0.1)
            if abs(box[1] - last[1]) > 0.5 * height or box[0] - last[2] > 0.6 * height or box[0] < last[0] - height:
                flush()
        chars.append((ch, box, i))
    flush()
    return out


def render(page):
    return np.asarray(page.render(scale=SCALE).to_pil().convert("RGB"))


def read(source):
    """Yield (image, page_size, words) for each page of a path or bytes."""
    doc = pdfium.PdfDocument(source)
    try:
        for n in range(len(doc)):
            page = doc[n]
            text = page.get_textpage()
            yield render(page), page.get_size(), words_of(text, n)
            text.close()
            page.close()
    finally:
        doc.close()
