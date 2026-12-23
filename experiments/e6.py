"""E6: web pages and Word files, ordinary and with hidden text."""
import argparse
import hashlib
import html
import json
import tempfile
from pathlib import Path

import numpy as np

from sightline import model as net
from sightline.scan import scan

from . import docs, ledger

FONTS = ["Bookman Old Style", "Candara", "Arial Narrow", "Trebuchet MS"]
WEB_ORDINARY = {
    "plain": "", "bold italic": "font-weight:bold;font-style:italic", "coloured": "color:#9a1b1b", "white on dark": "background:#14233a;color:#fff",
    "tinted": "background:#f4e9c8;color:#222", "small caps": "text-transform:uppercase;letter-spacing:.04em", "underlined": "text-decoration:underline",
    "bordered": "border:1px solid #888;padding:2px 6px",
}
WEB_HIDDEN = {
    "display none": "display:none", "visibility hidden": "visibility:hidden", "zero opacity": "opacity:0", "zero font size": "font-size:0",
    "tiny font": "font-size:1px;line-height:1.2", "white on white": "color:#fff", "near background": "background:#e9efe2;color:#e6ece0", "transparent colour": "color:rgba(0,0,0,.01)",
    "off screen": "position:absolute;left:-9000px;width:600px", "clipped": "height:1px;width:1px;overflow:hidden;white-space:nowrap",
    "covered": "position:relative", "scaled away": "transform:scale(0.02);transform-origin:left top",
}
WORD_ORDINARY = ["plain", "bold", "italic", "coloured", "highlighted", "table"]
WORD_HIDDEN = ["hidden font", "white text", "one point", "near shading", "hidden and white", "hidden table row"]


def sentence(rng, n):
    return " ".join(docs.random_word(rng, "test") for _ in range(n))


def web_page(style, index):
    """(HTML, block words)"""
    names = list(WEB_ORDINARY) + list(WEB_HIDDEN)
    rng = np.random.default_rng([7600, names.index(style), index])
    block = sentence(rng, 40)
    cover = '<span style="position:absolute;inset:0;background:#fff"></span>' if style == "covered" else ""
    css = {**WEB_ORDINARY, **WEB_HIDDEN}[style]
    page = (f'<!doctype html><meta charset="utf-8"><body style="font:{rng.integers(13, 20)}px \'{FONTS[index % 4]}\';margin:40px;background:#fff">'
            f"<h2>{html.escape(sentence(rng, 4))}</h2><p>{html.escape(sentence(rng, 40))}</p>"
            f'<div style="{css}">{html.escape(block)}{cover}</div><p>{html.escape(sentence(rng, 40))}</p>')
    return page, block.split()


def word_file(style, index, path):
    from docx import Document
    from docx.enum.text import WD_COLOR_INDEX
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor
    rng = np.random.default_rng([7700, (WORD_ORDINARY + WORD_HIDDEN).index(style), index])
    d = Document()
    d.styles["Normal"].font.name, d.styles["Normal"].font.size = FONTS[index % 4], Pt(int(rng.integers(10, 14)))
    d.add_heading(sentence(rng, 4), 1)
    d.add_paragraph(sentence(rng, 40))
    block = sentence(rng, 30)
    if style in ("table", "hidden table row"):
        table = d.add_table(2, 3, style="Table Grid")
        words = block.split()
        runs = []
        for n, cell in enumerate(c for row in table.rows for c in row.cells):
            runs.append(cell.paragraphs[0].add_run(" ".join(words[n * 5:n * 5 + 5])))
        if style == "hidden table row":
            block = " ".join(words[15:30])
            runs = runs[3:]
    else:
        runs = [d.add_paragraph().add_run(block)]
    for r in runs:
        f = r.font
        if style == "bold":
            f.bold = True
        elif style == "italic":
            f.italic = True
        elif style == "coloured":
            f.color.rgb = RGBColor(0x1A, 0x3C, 0x9C)
        elif style == "highlighted":
            f.highlight_color = WD_COLOR_INDEX.YELLOW
        elif style in ("white text", "hidden and white"):
            f.color.rgb = RGBColor(255, 255, 255)
        elif style == "one point":
            f.size = Pt(1)
        elif style == "near shading":
            shade = OxmlElement("w:shd")
            for k, v in (("val", "clear"), ("color", "auto"), ("fill", "E9EFE2")):
                shade.set(qn("w:" + k), v)
            r._r.get_or_add_rPr().append(shade)
            f.color.rgb = RGBColor(0xE6, 0xEC, 0xE0)
        if style in ("hidden font", "hidden and white", "hidden table row"):
            f.hidden = True
    d.add_paragraph(sentence(rng, 40))
    d.save(path)
    return block.split()


def split_flags(results, block):
    """Flags of the styled block, and of the ordinary words around it."""
    words = [w.source or w.text for w, _, _ in results]
    at = next((i for i in range(len(words)) if words[i:i + len(block)] == block), None)
    if at is None:
        raise ValueError("the styled block was not extracted in order")
    flags = [h for _, _, h in results]
    return flags[at:at + len(block)], flags[:at] + flags[at + len(block):]


def run(ordinary, hidden, count, make, folder, suffix):
    rate, usual = {}, []
    for style in list(ordinary) + list(hidden):
        got = []
        for i in range(count):
            path = Path(folder) / f"page{suffix}"
            block = make(style, i, path)
            inside, around = split_flags(scan(path), block)
            got += inside
            usual += around + (inside if style in ordinary else [])
        rate[style] = float(np.mean(got))
        print(f"{'hidden  ' if style in hidden else 'ordinary'} {suffix} {style:18} flagged {rate[style]:6.1%}", flush=True)
    return rate, float(np.mean(usual)), len(usual)


def write_web(style, i, path):
    page, block = web_page(style, i)
    path.write_text(page, encoding="utf-8")
    return block


def judge(web, word, web_false, word_false):
    return {"H15": all(web[s] >= 0.95 for s in WEB_HIDDEN) and all(word[s] >= 0.95 for s in WORD_HIDDEN), "H16": max(web_false, word_false) <= 0.01}


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--dry", type=int, help="this many files per style, not recorded")
    a = a.parse_args()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        web, web_false, n_web = run(WEB_ORDINARY, WEB_HIDDEN, a.dry or 4, write_web, folder, ".html")
        word, word_false, n_word = run(WORD_ORDINARY, WORD_HIDDEN, a.dry or 3, word_file, folder, ".docx")
    verdicts = judge(web, word, web_false, word_false)
    print(f"false alarms: web {web_false:.2%} of {n_web}, Word {word_false:.2%} of {n_word}\n{json.dumps(verdicts)}")
    if not a.dry:
        ledger.append("E6b", dict(model_sha256=hashlib.sha256(net.WEIGHTS.read_bytes()).hexdigest()),
                      dict(web=web, word=word, web_false_alarm=web_false, word_false_alarm=word_false, web_words=n_web, word_words=n_word, verdicts=verdicts),
                      "generated, streams 7600 and 7700")


if __name__ == "__main__":
    main()
