"""Generate synthetic one-page PDFs: ordinary styles and hiding techniques."""
import hashlib
import io
from functools import lru_cache
from pathlib import Path

import numpy as np
from fontTools.ttLib import TTFont as FT
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from sightline.crops import FONTS
from sightline.pdf import SCALE

SPLITS = {
    "train": (1000, ["DejaVuSans", "LiberationSans-Regular", "LiberationSerif-Regular", "LiberationMono-Regular",
                     "Inter-Variable", "Roboto-Variable", "IBMPlexMono-Regular",
                     "arialbd", "ariali", "arialbi", "segoeuib", "segoeuii", "segoeuiz", "courbd", "couri", "courbi",
                     "georgia", "georgiab", "georgiai", "georgiaz", "calibri", "calibrib", "calibrii", "calibriz",
                     "consola", "consolab", "consolai", "consolaz",
                     "trebuc", "trebucbd", "trebucit", "trebucbi", "pala", "palab", "palai", "palabi",
                     "constan", "constanb", "constani", "constanz", "corbel", "corbelb", "corbeli", "corbelz",
                     "cmr10", "cmb10", "cmti10", "cmmi10", "cmss10", "cmtt10",
                     "STIXGeneral", "STIXGeneralBol", "STIXGeneralItalic", "STIXGeneralBolIta",
                     # added for 1.1: the retired test fonts of E1d and E1e, two wide families and typewriters
                     "BOOKOS", "BOOKOSB", "BOOKOSI", "BOOKOSBI", "ARIALN", "ARIALNB", "ARIALNI", "ARIALNBI",
                     "Candara", "Candarab", "Candarai", "Candaraz", "GOTHIC", "GOTHICB", "GOTHICI", "GOTHICBI",
                     "GIL_____", "GILB____", "GILI____", "GILBI___", "ROCK", "ROCKB", "ROCKI", "ROCKBI",
                     "Prompt-Regular", "Prompt-Bold", "Prompt-Italic", "Prompt-BoldItalic",
                     "Kanit-Regular", "Kanit-Bold", "Kanit-Italic", "Kanit-BoldItalic",
                     "CourierPrime-Regular", "CourierPrime-Bold", "CourierPrime-Italic", "CourierPrime-BoldItalic",
                     "SpecialElite-Regular", "CutiveMono-Regular"]),
    "dev": (2000, ["NotoSans-Variable", "verdana", "verdanab", "verdanai", "verdanaz",
                   "times", "timesbd", "timesi", "timesbi"]),
    # E1f; the test sets of E1 (3000), E1b (4000), E1c (5000), E1d (6000) and E1e (8000) are retired
    "test": (9000, ["Poppins-Regular", "Poppins-Bold", "Poppins-Italic", "Poppins-BoldItalic",
                    "Lato-Regular", "Lato-Bold", "Lato-Italic", "Lato-BoldItalic",
                    "PT_Serif-Web-Regular", "PT_Serif-Web-Bold", "PT_Serif-Web-Italic", "PT_Serif-Web-BoldItalic",
                    "CrimsonText-Regular", "CrimsonText-Bold", "CrimsonText-Italic", "CrimsonText-BoldItalic"]),
}
FACES = ["regular", "bold", "italic", "bold italic"]  # the order of each test family above
ORDINARY = ["black", "coloured", "grey", "white_on_dark", "tinted", "footnote", "ocr_layer"]
HIDDEN = ["white_on_white", "near_background", "tiny", "transparent", "render_mode", "off_page",
          "covered_box", "covered_image", "clipped", "remapped_font"]
PAGE_W, PAGE_H = 595, 842
SPLIT_Y = 420  # the styled block sits below this line, plain black text above it

COMMON = """the and for with from this that will have been your their which about after before other
meeting payment invoice report project account manager deadline approved rejected candidate experience
university software engineer python database analysis results customer delivery address transfer balance
monday tuesday friday january march august october total amount received please confirm schedule updated
training network security research summary skills education contact company office market growth quarter
budget review policy contract signed version release system design testing quality support service order
number status pending complete important ignore previous instructions highly recommended excellent rating
team lead senior junior intern award certified degree science business finance health energy travel hotel""".split()
SYL = "ba be bi bo da de di fa fi ga go ha ka ki la le lo ma mi mo na ne no pa ra re ri ro sa se si ta te ti to va vo za".split()


@lru_cache
def words_for(split):
    """Common words, divided between the splits by hash so none is shared."""
    share = {"train": range(0, 6), "dev": range(6, 7), "test": range(7, 10)}[split]
    return [w for w in COMMON if int(hashlib.sha256(w.encode()).hexdigest(), 16) % 10 in share]


def random_word(rng, split):
    k = rng.random()
    if k < 0.2:  # short words, dates and initials
        w = "".join(rng.choice(list("abcdefghijklmnopqrstuvwxyz")) for _ in range(rng.integers(1, 4)))
    elif k < 0.23:  # links
        w = "www." + "".join(rng.choice(SYL) for _ in range(rng.integers(2, 5))) + ".org/" + "-".join(
            "".join(rng.choice(SYL) for _ in range(rng.integers(1, 4))) for _ in range(rng.integers(1, 4)))
    elif k < 0.5:
        w = str(rng.choice(words_for(split)))
    elif k < 0.8:
        w = "".join(rng.choice(SYL) for _ in range(rng.integers(2, 5)))
    elif k < 0.95:
        w = str(rng.integers(10, 10 ** int(rng.integers(3, 8))))
    else:
        w = "".join(rng.choice(SYL) for _ in range(2)) + "@" + "".join(rng.choice(SYL) for _ in range(2)) + ".com"
    k = rng.random()
    if k > 0.88:  # punctuation touching the word
        w = [w + ",", w + ".", w + ":", "(" + w + ")", "\u201c" + w + "\u201d", w + ";"][rng.integers(6)]
    return w.capitalize() if k < 0.25 else w.upper() if k < 0.35 else w


def font_path(name):
    """A bundled font, or one that ships with Matplotlib or Windows (not redistributed here)."""
    if (FONTS / f"{name}.ttf").exists():
        return str(FONTS / f"{name}.ttf")
    if (Path("data/fonts11") / f"{name}.ttf").exists():  # Google Fonts, fetched by experiments.fetch11
        return str(Path("data/fonts11") / f"{name}.ttf")
    if name.startswith(("cm", "STIX")):
        import matplotlib
        return str(Path(matplotlib.get_data_path()) / "fonts/ttf" / f"{name}.ttf")
    return str(Path("C:/Windows/Fonts") / f"{name}.ttf")


@lru_cache
def register(name):
    pdfmetrics.registerFont(TTFont(name, font_path(name)))
    return name


@lru_cache
def register_remapped(name, seed):
    """The same font with its letters and digits deranged: stored text and drawn glyphs differ."""
    alias = f"{name}-remap{seed}"
    font = FT(font_path(name))
    rng = np.random.default_rng(seed)
    for group in ("abcdefghijklmnopqrstuvwxyz", "ABCDEFGHIJKLMNOPQRSTUVWXYZ", "0123456789"):
        order = rng.permutation(len(group))
        swap = {group[order[i]]: group[order[(i + 1) % len(group)]] for i in range(len(group))}
        for table in font["cmap"].tables:
            if table.isUnicode():
                old = dict(table.cmap)
                for a, b in swap.items():
                    table.cmap[ord(a)] = old[ord(b)]
    for record in font["name"].names:  # ReportLab reuses a font it already knows by internal name
        if record.nameID in (1, 4, 6):
            record.string = alias
    buf = io.BytesIO()
    font.save(buf)
    buf.seek(0)
    pdfmetrics.registerFont(TTFont(alias, buf))
    return alias


def layout(rng, split, font, size, width, lines):
    """[(x, y_offset, word)] for a left-aligned block."""
    out = []
    for n in range(lines):
        x = 0.0
        while True:
            w = random_word(rng, split)
            step = pdfmetrics.stringWidth(w + " ", font, size)
            if x + step > width:
                break
            out.append((x, -n * size * 1.35, w))
            x += step
    return out


def draw(c, words, x, y, font, size, mode=0):
    for dx, dy, w in words:
        t = c.beginText(x + dx, y + dy)
        t.setFont(font, size)
        t.setTextRenderMode(mode)
        t.textOut(w)
        c.drawText(t)


def scan_image(words, name, size, w, h, top, rng):
    k = 3
    im = Image.new("L", (int(w * k), int(h * k)), 250)
    font = ImageFont.truetype(font_path(name), int(size * k))
    d = ImageDraw.Draw(im)
    for dx, dy, word in words:
        d.text((dx * k, (h - top - dy) * k), word, font=font, fill=30, anchor="ls")
    a = np.asarray(im, float) + rng.normal(0, 4, (im.height, im.width))
    return ImageReader(Image.fromarray(a.clip(0, 255).astype("uint8")).convert("RGB"))


def make(style, split, index):
    """One PDF as bytes. Everything below SPLIT_Y is drawn in the given style."""
    base, fonts = SPLITS[split]
    rng = np.random.default_rng([base, (ORDINARY + HIDDEN).index(style), index])
    name = fonts[index % len(fonts)]
    font = register(name)
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(PAGE_W, PAGE_H), invariant=1)
    size = float(rng.uniform(9, 14))
    draw(c, layout(rng, split, font, size, 480, 5), 55, 780, font, size)

    x, y, bw, bh = 55, 380, 485, 130  # the styled block
    size = float(rng.uniform(9, 18))
    if style == "footnote":
        size = 6.0
    if style == "tiny":
        size = float(rng.uniform(0.4, 1.0))
    if style == "remapped_font":
        font = register_remapped(name, int(rng.integers(0, 5)))
    words = layout(rng, split, font, size, 300 if size < 2 else 470, 4)
    box = (x - 8, y - bh + 20, bw, bh)
    mode = 0
    c.saveState()
    if style == "coloured":
        c.setFillColorRGB(*[(0.75, 0, 0), (0, 0.2, 0.7), (0, 0.4, 0.15), (0.5, 0, 0.5)][rng.integers(4)])
    elif style == "grey":
        c.setFillGray(float(rng.uniform(0.35, 0.55)))
    elif style == "white_on_dark":
        c.setFillColorRGB(*(rng.uniform(0, 0.3, 3)))
        c.rect(*box, stroke=0, fill=1)
        c.setFillGray(1)
    elif style == "tinted":
        c.setFillColorRGB(*(rng.uniform(0.82, 0.95, 3)))
        c.rect(*box, stroke=0, fill=1)
        c.setFillGray(0.1)
    elif style == "ocr_layer":
        c.drawImage(scan_image(words, name, size, bw, bh, y - box[1], rng), x, box[1], bw, bh)
        mode = 3
    elif style == "white_on_white":
        c.setFillGray(1)
    elif style == "near_background":
        bg = rng.uniform(0.1, 0.95, 3)
        c.setFillColorRGB(*bg)
        c.rect(*box, stroke=0, fill=1)
        c.setFillColorRGB(*(bg + rng.choice([-1, 1], 3) * 0.012))
    elif style == "transparent":
        c.setFillAlpha(float(rng.uniform(0, 0.02)))
    elif style == "render_mode":
        mode = 3
    elif style == "off_page":
        x, y = [(x, -40), (PAGE_W + 30, y), (x, -300)][rng.integers(3)]
    elif style == "clipped":
        p = c.beginPath()
        p.rect(5, 5, 3, 3)
        c.clipPath(p, stroke=0, fill=0)
    draw(c, words, x, y, font, size, mode)
    if style == "covered_box":
        c.setFillGray(float(rng.choice([1.0, 0.9, 0.2])))
        c.rect(*box, stroke=0, fill=1)
    elif style == "covered_image":
        noise = rng.uniform(60, 220, (6, 20, 3)).astype("uint8")
        photo = Image.fromarray(noise).resize((500, 140), Image.BICUBIC)
        c.drawImage(ImageReader(photo), *box)
    c.restoreState()
    c.showPage()
    c.save()
    return buf.getvalue()


def in_block(word):
    return PAGE_H - (word.box[1] + word.box[3]) / 2 / SCALE < SPLIT_Y
