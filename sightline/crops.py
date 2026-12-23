"""Turn a word into the two-channel image the network sees."""
import unicodedata
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

H, W = 32, 128
FONTS = Path(__file__).parent / "fonts"
INK = 24 / 255  # the least contrast at which a symbol the network cannot compare counts as drawn


@lru_cache(maxsize=4)
def _font(name="DejaVuSans.ttf", size=40):
    return ImageFont.truetype(str(FONTS / name), size)


@lru_cache(maxsize=4000)
def _drawable(ch):
    font = _font()
    if ch.isspace():
        return False
    blank = font.getmask("\U0010fffe")
    mask = font.getmask(ch)
    return not (mask.size == blank.size and bytes(mask) == bytes(blank))


@lru_cache(maxsize=20000)
def normal(text):
    """Ligatures and full-width forms as plain letters; soft hyphens and joiners dropped."""
    return "".join(c for c in unicodedata.normalize("NFKC", text) if unicodedata.category(c) not in ("Cf", "Mn"))


@lru_cache(maxsize=20000)
def comparable(text):
    """Can the word be drawn for comparison? Lone symbols and scripts outside the font cannot."""
    t = normal(text)
    return any(c.isalnum() for c in t) and all(_drawable(c) for c in t)


@lru_cache(maxsize=20000)
def reference(text, width=W, small_capitals=False):
    """The claimed word, drawn cleanly in the same line-height frame, `width` columns wide."""
    font, text = _font(), normal(text)
    ascent, descent = font.getmetrics()
    if small_capitals:  # stored in lower case, printed as smaller capitals on the same baseline
        parts = [(c.upper(), _font(size=30)) if unicodedata.category(c) == "Ll" else (c, font) for c in text]
        im = Image.new("L", (max(int(sum(f.getlength(c) for c, f in parts)), 1), ascent + descent), 0)
        draw, x = ImageDraw.Draw(im), 0
        for c, f in parts:
            draw.text((x, ascent), c, font=f, fill=255, anchor="ls")
            x += f.getlength(c)
    else:
        im = Image.new("L", (max(int(font.getlength(text)), 1), ascent + descent), 0)
        ImageDraw.Draw(im).text((0, 0), text, font=font, fill=255)
    out = np.zeros((H, W), np.float32)
    out[:, :width] = np.asarray(im.resize((width, H), Image.BILINEAR), dtype=np.float32) / 255
    return out


def cut(image, word):
    """The word's own patch of the page, turned upright; parts off the page are None."""
    left, top, right, bottom = word.box
    if word.angle:
        w, h = int(np.ceil(right - left)), int(np.ceil(bottom - top))
        if not (0 < w < 4000 and 0 < h < 4000):
            return None
        c, s = np.cos(np.radians(word.angle)), np.sin(np.radians(word.angle))
        x, y = np.meshgrid(np.arange(w) + 0.5, np.arange(h) + 0.5)
        px = np.floor(left + c * x - s * y).astype(int)
        py = np.floor(top + s * x + c * y).astype(int)
        inside = (px >= 0) & (py >= 0) & (px < image.shape[1]) & (py < image.shape[0])
        return image[py.clip(0, image.shape[0] - 1), px.clip(0, image.shape[1] - 1)], inside
    x0, x1 = int(np.floor(left)), int(np.ceil(right))
    y0, y1 = int(np.floor(top)), int(np.ceil(bottom))
    h, w = image.shape[:2]
    x0c, x1c, y0c, y1c = max(x0, 0), min(x1, w), max(y0, 0), min(y1, h)
    if x1c - x0c < 1 or y1c - y0c < 1 or (y1 - y0) * (x1 - x0) >= 16e6:
        return None
    full = np.zeros((y1 - y0, x1 - x0, 3), np.uint8)
    inside = np.zeros((y1 - y0, x1 - x0), bool)
    full[y0c - y0:y1c - y0, x0c - x0:x1c - x0] = image[y0c:y1c, x0c:x1c]
    inside[y0c - y0:y1c - y0, x0c - x0:x1c - x0] = True
    return full, inside


def _window(a):
    """Sum over the 5 x 5 pixels around each place."""
    t = np.pad(a.astype(np.int32), 3).cumsum(0).cumsum(1)
    return t[5:-1, 5:-1] - t[:-6, 5:-1] - t[5:-1, :-6] + t[:-6, :-6]


def pale(diff):
    """What is drawn in one pale tone, with the darker print that runs over it taken out. None if there is no such tone."""
    level = np.floor(diff + 0.5).astype(np.int64)
    tones = np.bincount(level.ravel(), minlength=256)
    top = int(level.max()) // 2
    if top <= 12:
        return None
    tone = 12 + int(tones[12:top].argmax())
    band = np.abs(level - tone) <= max(3, tone // 4)
    over = level > tone + max(3, tone // 4)
    if band.sum() < 0.05 * band.size:
        return None
    return np.where(2 * _window(band) > _window(~over), tone, 0).astype(np.float32)


def pixels_u8(image, word, under=False):
    """(contrast against the local background, columns used), letters in their natural proportions.
    With `under`, only the palest tone that is drawn there."""
    got = cut(image, word)
    if got is None or not got[1].any():
        return np.zeros((H, W), np.uint8), W
    patch, inside = got
    patch = patch.astype(np.float32)
    diff = np.abs(patch - np.median(patch[inside], axis=0)).max(axis=2) * inside
    if under and (diff := pale(diff)) is None:
        return np.zeros((H, W), np.uint8), W
    width = int(np.clip(round(H * diff.shape[1] / diff.shape[0]), 4, W))
    out = np.zeros((H, W), np.uint8)
    out[:, :width] = np.asarray(Image.fromarray(diff).resize((width, H), Image.BILINEAR)).round()
    return out, width


def pair(image, word, small_capitals=False, under=False):
    p, width = pixels_u8(image, word, under)
    return np.stack([p.astype(np.float32) / 255, reference(word.text, width, small_capitals)])
