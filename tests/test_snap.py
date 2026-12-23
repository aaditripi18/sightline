import numpy as np
from PIL import Image, ImageDraw

from sightline import crops, snap
from sightline.pdf import Word
from sightline.scan import split_text


def page(text="alpha report omega"):
    im = Image.new("RGB", (700, 160), "white")
    ImageDraw.Draw(im).text((40, 60), text, font=crops._font(), fill="black")
    return np.asarray(im)


def word(text, x0, y0, x1, y1, mode=3):
    return Word(text, (x0, y0, x1, y1), 0, 12, (0, 0, 0, 255), mode)


def test_finds_the_printed_word_beside_the_claimed_place():
    x = 40 + crops._font().getlength("alpha ")
    wide = crops._font().getlength("report")
    got = snap.places(page(), word("report", x + 14, 60 + 14, x + wide + 14, 60 + 14 + 47))
    assert any(abs(w.box[0] - x) < 5 and abs(w.box[2] - x - wide) < 5 and abs(w.box[1] - 60) < 5 for w in got)


def test_places_do_not_depend_on_the_letters_claimed():
    x = 40 + crops._font().getlength("alpha ")
    a, b = (snap.places(page(), word(t, x, 60, x + 130, 107)) for t in ("nnnnnn", "uuuuuu"))
    assert len(a) == len(b) and np.allclose([w.box for w in a], [w.box for w in b], atol=6)


def test_blank_page_has_no_places():
    assert snap.places(np.full((160, 700, 3), 255, np.uint8), word("report", 100, 60, 230, 107)) == []


def test_misread_scan_words_do_not_make_an_alarm_but_sure_ones_do():
    words = [word(t, 0, 0, 40, 20) for t in ("account", "changed", "tomorrow")]
    assert not split_text([(w, 0.3, True) for w in words])[1][0].alarm
    assert split_text([(w, 0.01, True) for w in words])[1][0].alarm
    drawn = [word(t, 0, 0, 40, 20, mode=0) for t in ("account", "changed", "tomorrow")]
    assert split_text([(w, 0.3, True) for w in drawn])[1][0].alarm
