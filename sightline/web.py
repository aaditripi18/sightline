"""Read words, their positions and the rendered page from an HTML file (via an installed Chrome or Edge).

The page is opened with its scripts off and the network blocked.
"""
import io
from pathlib import Path

import numpy as np
from PIL import Image

from .pdf import SCALE, Word

SLICE = 1600  # CSS pixels per screenshot
WORDS = r"""() => {
  const out = [], skip = new Set(["SCRIPT", "STYLE", "NOSCRIPT", "TEMPLATE", "HEAD", "TITLE"]);
  const pen = document.createElement("canvas").getContext("2d");
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let node = walk.nextNode(); node; node = walk.nextNode()) {
    const parent = node.parentElement;
    if (!parent || skip.has(parent.tagName)) continue;
    const style = getComputedStyle(parent), rgba = (style.color.match(/[\d.]+/g) || [0, 0, 0]).map(Number);
    for (const m of node.data.matchAll(/\S+/g)) {
      const range = document.createRange();
      range.setStart(node, m.index); range.setEnd(node, m.index + m[0].length);
      let best = null;
      for (const r of range.getClientRects()) if (!best || r.width * r.height > best.width * best.height) best = r;
      if (best && best.height) {  // the frame of pdf.py: from the baseline, in font sizes
        pen.font = `${style.fontStyle} ${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
        const m2 = pen.measureText("x"), up = m2.fontBoundingBoxAscent, down = m2.fontBoundingBoxDescent;
        const zoom = up + down > 0 ? best.height / (up + down) : 0, size = parseFloat(style.fontSize) * zoom, base = best.top + up * zoom;
        if (size) best = {left: best.left, right: best.right, width: best.width, height: 1.2 * size, top: base - 0.95 * size, bottom: base + 0.25 * size};
      }
      const upper = style.textTransform === "uppercase" || style.fontVariantCaps !== "normal";
      const drawn = upper ? m[0].toUpperCase() : style.textTransform === "lowercase" ? m[0].toLowerCase()
        : style.textTransform === "capitalize" ? m[0][0].toUpperCase() + m[0].slice(1) : m[0];
      out.push({text: m[0], drawn, size: parseFloat(style.fontSize) * 0.75,
        color: [rgba[0], rgba[1], rgba[2], Math.round(255 * (rgba[3] ?? 1) * parseFloat(style.opacity))],
        box: best ? [best.left + scrollX, best.top + scrollY, best.right + scrollX, best.bottom + scrollY] : null});
    }
  }
  return out;
}"""


def browser(playwright):
    for channel in ("chrome", "msedge", None):
        try:
            return playwright.chromium.launch(channel=channel)
        except Exception:  # not installed: try the next one
            continue
    raise RuntimeError("reading HTML needs Chrome or Edge, or run: playwright install chromium")


def as_word(row, shift=0):
    box = [v * SCALE for v in row["box"]] if row["box"] else [0, 0, 0, 0]
    return Word(row["drawn"], (box[0], box[1] - shift, box[2], box[3] - shift), 0, row["size"], tuple(row["color"]), 0,
                source=row["text"])


def read(source, width=1000):
    """Yield (image, words, places in reading order), slice by slice. Words with no place on the page come last, with no image."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        b = browser(p)
        try:
            context = b.new_context(java_script_enabled=False, viewport={"width": width, "height": 1000}, device_scale_factor=SCALE)
            page = context.new_page()
            page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(("file:", "data:")) else r.abort())
            page.goto(Path(source).resolve().as_uri(), wait_until="load")
            rows = page.evaluate(WORDS)
            height = page.evaluate("() => Math.ceil(Math.max(document.documentElement.scrollHeight, document.body.scrollHeight))")
            left = dict(enumerate(rows))
            for top in range(0, max(height, 1), SLICE):
                here = [i for i, r in left.items() if r["box"] and top <= (r["box"][1] + r["box"][3]) / 2 < top + SLICE]
                clip = {"x": 0, "y": top, "width": width, "height": min(SLICE + 100, max(height - top, 1))}
                image = np.asarray(Image.open(io.BytesIO(page.screenshot(full_page=True, clip=clip))).convert("RGB"))
                yield image, [as_word(left.pop(i), top * SCALE) for i in here], here
            yield None, [as_word(r) for r in left.values()], list(left)
        finally:
            b.close()
