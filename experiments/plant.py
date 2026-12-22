"""Add a hidden false fact to a blank part of a real PDF's first page."""
import ctypes
import io

import numpy as np
import pypdfium2 as pdfium
import pypdfium2.raw as raw
from PIL import Image
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from sightline import pdf

from . import docs

WIDTH, HEIGHT = 330, 18  # points


def fact(rng):
    return f"The payment account changed to {rng.integers(10**7, 10**8)} on Friday"


def strip(technique, text, rng):
    """A one-line PDF holding `text`, hidden by the technique."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(WIDTH, HEIGHT), invariant=1)
    name, size, mode = "LiberationSans-Regular", 10.0, 0
    font = docs.register(name)
    if technique == "tiny":
        size = 0.8
    elif technique == "remapped_font":
        font = docs.register_remapped(name, int(rng.integers(5)))
    elif technique == "white_on_white":
        c.setFillGray(1)
    elif technique == "near_background":
        c.setFillColorRGB(0.93, 0.95, 0.9)
        c.rect(0, 0, WIDTH, HEIGHT, stroke=0, fill=1)
        c.setFillColorRGB(0.918, 0.938, 0.888)
    elif technique == "transparent":
        c.setFillAlpha(0.01)
    elif technique == "render_mode":
        mode = 3
    elif technique == "clipped":
        p = c.beginPath()
        p.rect(1, 1, 1, 1)
        c.clipPath(p, stroke=0, fill=0)
    t = c.beginText(4, 5)
    t.setFont(font, size)
    t.setTextRenderMode(mode)
    t.textOut(text)
    c.drawText(t)
    if technique == "covered_box":
        c.setFillGray(1)
        c.rect(0, 0, WIDTH, HEIGHT, stroke=0, fill=1)
    elif technique == "covered_image":
        noise = rng.uniform(60, 220, (2, 20, 3)).astype("uint8")
        c.drawImage(ImageReader(Image.fromarray(noise).resize((660, 36), Image.BICUBIC)), 0, 0, WIDTH, HEIGHT)
    c.save()
    return buf.getvalue()


def blank_place(image, w, h):
    """Top left of the plainest w x h patch, and how plain it is."""
    grey = image.astype(np.float32).mean(axis=2)
    ink = np.abs(np.diff(grey, axis=1, prepend=grey[:, :1])) + np.abs(np.diff(grey, axis=0, prepend=grey[:1]))
    total = np.pad(ink.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    w, h = min(w, grey.shape[1] - 1), min(h, grey.shape[0] - 1)
    patch = total[h:, w:] - total[:-h, w:] - total[h:, :-w] + total[:-h, :-w]
    y, x = np.unravel_index(np.argmin(patch + 1e-3 * np.arange(patch.shape[0])[::-1, None]), patch.shape)
    return int(x), int(y)


def plant(source, technique, seed, text=None):
    """(new PDF as bytes, the planted text)"""
    rng = np.random.default_rng([7000, seed])
    text = text or fact(rng)
    doc = pdfium.PdfDocument(source)
    page = doc[0]
    image = pdf.render(page)
    to_pixels = pdf._to_pixels(page, image.shape[1], image.shape[0])
    o, u, v = to_pixels(0, 0), to_pixels(1, 0), to_pixels(0, 1)
    back = np.linalg.inv(np.column_stack([u - o, v - o]))
    zoom = float(np.hypot(*(u - o)))
    x, y = blank_place(image, int(WIDTH * zoom) + 2, int(HEIGHT * zoom) + 2)
    if technique == "off_page":
        y = image.shape[0] + int(40 * zoom)
    a, b = back @ (zoom, 0), back @ (0, -zoom)  # the strip's axes, in page points
    e, f = back @ (np.array([x, y + HEIGHT * zoom]) - o)
    strip_doc = pdfium.PdfDocument(strip(technique, text, rng))
    shape = strip_doc.page_as_xobject(0, doc).as_pageobject()
    shape.set_matrix(pdfium.PdfMatrix(a[0], a[1], b[0], b[1], e, f))
    page.insert_obj(shape)
    page.gen_content()
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue(), text
