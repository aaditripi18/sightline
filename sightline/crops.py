"""Turn a word into the two-channel image the network sees."""
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

H, W = 32, 128
FONTS = Path(__file__).parent / "fonts"


@lru_cache(maxsize=4)
def _font(name="DejaVuSans.ttf", size=40):
    return ImageFont.truetype(str(FONTS / name), size)


@lru_cache(maxsize=20000)
def reference(text):
    """The claimed word, drawn cleanly in the same line-height frame."""
    font = _font()
    ascent, descent = font.getmetrics()
    width = max(int(font.getlength(text)), 1)
    im = Image.new("L", (width, ascent + descent), 0)
    ImageDraw.Draw(im).text((0, 0), text, font=font, fill=255)
    return np.asarray(im.resize((W, H), Image.BILINEAR), dtype=np.float32) / 255


def pixels_u8(image, box, page_height, scale):
    """Contrast against the local background at the word's position."""
    left, bottom, right, top = box
    x0, x1 = int(np.floor(left * scale)), int(np.ceil(right * scale))
    y0, y1 = int(np.floor((page_height - top) * scale)), int(np.ceil((page_height - bottom) * scale))
    h, w = image.shape[:2]
    x0c, x1c, y0c, y1c = max(x0, 0), min(x1, w), max(y0, 0), min(y1, h)
    if x1c - x0c < 1 or y1c - y0c < 1:
        return np.zeros((H, W), np.uint8)
    crop = image[y0c:y1c, x0c:x1c].astype(np.float32)
    background = np.median(crop.reshape(-1, 3), axis=0)
    diff = np.abs(crop - background).max(axis=2)
    full = np.zeros((y1 - y0, x1 - x0), np.float32) if (y1 - y0) * (x1 - x0) < 4e6 else None
    if full is None:
        return np.zeros((H, W), np.uint8)
    full[y0c - y0:y1c - y0, x0c - x0:x1c - x0] = diff
    return np.asarray(Image.fromarray(full).resize((W, H), Image.BILINEAR)).round().astype(np.uint8)


def pixels(image, box, page_height, scale):
    return pixels_u8(image, box, page_height, scale).astype(np.float32) / 255


def pair(image, word, page_height, scale):
    return np.stack([pixels(image, word.box, page_height, scale), reference(word.text)])
