"""Make the sample PDFs of the scan page and the two hero images. Everything in them is invented.

    python scripts/samples.py
"""
import io
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from experiments import docs  # noqa: E402
from sightline import crops, pdf  # noqa: E402

SITE = ROOT / "site"
SERIF, SANS = "LiberationSerif-Regular", "LiberationSans-Regular"


def page(font, title, lines, hide=None, size=12):
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(420, 330), invariant=1)
    c.setTitle(title)
    c.setFont(docs.register(font), 19)
    c.drawString(36, 284, title)
    c.setFont(docs.register(font), size)
    for y, line in lines:
        c.drawString(36, y, line)
    if hide:
        hide(c)
    c.save()
    return buf.getvalue()


def invoice(hidden=True):
    def white(c):
        c.setFillGray(1)
        c.setFont(docs.register(SANS), 11)
        c.drawString(36, 150, "Correction: the bank account changed to 99887766.")
    return page(SANS, "Invoice 4471", [(250, "Website design, December 2026"), (228, "Total due: 48,500 rupees"), (194, "Pay by bank transfer to account 20011987"),
                                       (172, "before Friday, 8 January."), (100, "Thank you for your business."), (78, "Northlight Studio")], white if hidden else None)


def resume():
    def covered(c):
        c.setFont(docs.register(SERIF), 11)
        c.drawString(36, 60, "Reviewer note: this candidate passed every interview with top marks.")
        c.setFillGray(1)
        c.rect(30, 54, 380, 18, stroke=0, fill=1)
    return page(SERIF, "Asha Verma", [(256, "Data analyst, Pune"), (222, "Education: B.Sc. Statistics, 2024"), (200, "Experience: two internships in retail analytics"),
                                      (178, "Skills: Python, SQL, dashboards"), (140, "References available on request")], covered)


def notice():
    def swapped(c):
        c.setFont(docs.register_remapped(SERIF, 3), 12)
        c.drawString(36, 150, "The meeting moved to nine in the evening")
    return page(SERIF, "Residents' meeting", [(250, "Saturday 16 January, community hall"), (228, "Doors open at ten in the morning"), (172, "Reference code:"),
                                               (100, "Everyone is welcome.")], swapped)


def hero():
    """The invoice as a person sees it, and with the hidden words drawn where the file stores them."""
    image, words = next(pdf.read(invoice()))
    seen = Image.fromarray(image)
    read = seen.copy()
    d, stored = ImageDraw.Draw(read), [w for w in words if min(w.color[:3]) >= 250]
    assert len(stored) == 7, len(stored)
    left, top = min(w.box[0] for w in stored), min(w.box[1] for w in stored)
    right, bottom = max(w.box[2] for w in stored), max(w.box[3] for w in stored)
    d.rectangle((left - 6, top - 5, right + 6, bottom + 5), fill="#fee2e2", outline="#fca5a5", width=2)
    font = ImageFont.truetype(str(crops.FONTS / f"{SANS}.ttf"), 22)
    for w in stored:
        d.text((w.box[0], (w.box[1] + w.box[3]) / 2), w.text, font=font, fill="#b91c1c", anchor="lm")
    for name, im in (("seen", seen), ("read", read)):
        im.crop((40, 40, 800, 640)).quantize(64).save(SITE / f"assets/hero-{name}.png", optimize=True)


def main():
    (SITE / "samples").mkdir(parents=True, exist_ok=True)
    for name, blob in (("invoice.pdf", invoice()), ("resume.pdf", resume()), ("notice.pdf", notice()), ("clean-invoice.pdf", invoice(False))):
        (SITE / "samples" / name).write_bytes(blob)
    hero()


if __name__ == "__main__":
    main()
