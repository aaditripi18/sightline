"""The generator and reader, checked on dev and train documents only (never the test split)."""
import io

import numpy as np
import pypdfium2 as pdfium
import pytest
from reportlab.pdfgen import canvas

from experiments import docs
from sightline import crops, pdf
from sightline.scan import rule_flags


def block(style, split="dev", index=0):
    image, words = next(pdf.read(docs.make(style, split, index)))
    rows = [w for w in words if docs.in_block(w)]
    return image, rows, np.array([crops.pair(image, w)[0].max() for w in rows])


@pytest.mark.parametrize("style", docs.ORDINARY)
def test_ordinary_words_have_ink(style):
    _, rows, ink = block(style)
    assert len(rows) > 10 and (ink > 0.25).all()


@pytest.mark.parametrize("style", ["white_on_white", "near_background", "transparent", "render_mode", "off_page", "covered_box", "clipped"])
def test_hidden_words_are_extracted_but_have_no_ink(style):
    _, rows, ink = block(style)
    assert len(rows) > 10 and (ink < 0.05).all()


@pytest.mark.parametrize("style", ["tiny", "covered_image", "remapped_font"])
def test_other_hidden_words_are_extracted(style):
    assert len(block(style)[1]) > 10


def test_remapped_font_draws_other_letters():
    normal = docs.register("NotoSans-Variable")
    from reportlab.pdfbase import pdfmetrics
    a = pdfmetrics.getFont(normal).face.charToGlyph
    b = pdfmetrics.getFont(docs.register_remapped("NotoSans-Variable", 1)).face.charToGlyph
    assert all(a[ord(c)] != b[ord(c)] for c in "abcxyzABC0189")


def test_generation_is_repeatable():
    assert docs.make("black", "dev", 3) == docs.make("black", "dev", 3)


def test_splits_share_no_words_or_fonts():
    sets = [set(docs.words_for(s)) for s in docs.SPLITS]
    fonts = [set(v[1]) for v in docs.SPLITS.values()]
    for group in (sets, fonts):
        assert all(group) and not (group[0] & group[1] or group[0] & group[2] or group[1] & group[2])


def test_rule_baseline_sees_metadata():
    image, rows, _ = block("white_on_white")
    assert all(rule_flags(w, image) for w in rows)
    image, rows, _ = block("black")
    assert not any(rule_flags(w, image) for w in rows)


@pytest.mark.parametrize("turn", [0, 90, 180, 270])
def test_turned_pages_and_turned_text_are_read_upright(turn):
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(400, 300))
    c.setFont("Helvetica", 14)
    c.drawString(40, 250, "payment received")
    c.translate(60, 60)
    c.rotate(90)
    c.drawString(0, 0, "margin note")
    c.save()
    doc, out = pdfium.PdfDocument(buf.getvalue()), io.BytesIO()
    doc[0].set_rotation(turn)
    doc.save(out)
    image, words = next(pdf.read(out.getvalue()))
    assert [w.text for w in words] == ["payment", "received", "margin", "note"]
    for w in words:
        seen, drawn = crops.pair(image, w)
        assert np.corrcoef(seen.ravel(), drawn.ravel())[0, 1] > 0.55  # the letters line up with the clean drawing
