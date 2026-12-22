"""The decision rules of E2 to E6, and the pieces that make their data."""
import io

import numpy as np
import pytest

from experiments import data, docs, e2, e3, e4, e5, e6, plant
from sightline import crops, pdf
from sightline.scan import split_text


def test_e2_rules():
    good = dict(words=1000, flagged=5, files=20, false_alarm_files=2, planted=[True] * 19 + [False], ocr_flagged=6, seconds=1.0, ocr_seconds=3.0)
    assert all(e2.judge(**good).values())
    for key, value, rule in (("flagged", 6, "H6"), ("false_alarm_files", 3, "H7"), ("planted", [True] * 18 + [False] * 2, "H8"), ("ocr_seconds", 2.9, "H9"), ("ocr_flagged", 5, "H9")):
        assert not e2.judge(**{**good, key: value})[rule]


def test_e3_e4_e5_e6_rules():
    cells = [dict(ratio=r, flagged=f) for r, f in ((1.02, 1.0), (1.05, 0.95), (1.5, 0.5), (3, 0.01), (21, 0))]
    assert e3.judge(cells)["H10"] and not e3.judge(cells + [dict(ratio=4.5, flagged=0.011)])["H10"] and not e3.judge(cells + [dict(ratio=1.05, flagged=0.94)])["H10"]
    fooled, caught = {"faint 0.05": 0.05, "faint 0.10": 1, "smooth shades": 0.05, "shades and texture": 0.05}, {"one": 0, "two": 0, "half": 0.95, "all": 1}
    assert all(e4.judge(fooled, caught).values())
    assert not e4.judge({**fooled, "smooth shades": 0.06}, caught)["H11"] and not e4.judge(fooled, {**caught, "all": 0.9})["H12"] and not e4.judge({**fooled, "shades and texture": 0.06}, caught)["H17"]
    r = lambda h, k: dict(hidden=h, right=k)
    rates = {"m": {"as extracted": r(0.5, 0.4), "cleaned": r(0.02, 0.9), "never altered": r(0, 0.95)}}
    assert all(e5.judge(rates).values())
    assert not e5.judge({"m": {**rates["m"], "cleaned": r(0.03, 0.95)}})["H14"] and not e5.judge({"m": {**rates["m"], "as extracted": r(0.4, 0.5)}})["H13"]
    web, word = dict.fromkeys(e6.WEB_HIDDEN, 0.95), dict.fromkeys(e6.WORD_HIDDEN, 1.0)
    assert all(e6.judge(web, word, 0.01, 0.0).values())
    assert not e6.judge({**web, "covered": 0.94}, word, 0, 0)["H15"] and not e6.judge(web, word, 0, 0.011)["H16"]


@pytest.mark.parametrize("technique", docs.HIDDEN)
def test_planted_fact_is_stored_but_not_drawn(technique):
    before, after = docs.make("black", "dev", 0), None
    after, text = plant.plant(io.BytesIO(before), technique, 5)
    (old, old_words), (new, words) = next(pdf.read(before)), next(pdf.read(after))
    stored = [w.text for w in words]
    at = next(i for i in range(len(stored)) if stored[i:i + 8] == text.split())
    assert len(words) == len(old_words) + 8 and new.shape == old.shape
    if technique not in ("covered_image", "remapped_font", "near_background", "tiny"):
        assert np.abs(new.astype(int) - old).max() <= 4
    assert at >= 0


def test_real_file_split_is_fixed():
    assert [data.real_split(c + "abc") for c in "0123456789abcdef"] == ["learn"] * 3 + ["dev"] + ["test"] * 12


def test_contrast_ratio():
    lum = lambda v: v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    for ratio in (1.5, 3, 7):
        assert abs(1.05 / (lum(e3.grey_for(ratio, False)) + 0.05) - ratio) < 0.05
        assert abs((lum(e3.grey_for(ratio, True)) + 0.05) / 0.05 - ratio) < 0.1


def test_e5_documents_hold_both_values():
    clean, tampered, _, good, bad, _ = e5.document(3)
    text = lambda b: " ".join(w.text for _, ws in pdf.read(b) for w in ws)
    assert good in text(clean) and bad not in text(clean) and good in text(tampered) and bad in text(tampered)


def test_decoys_change_the_stated_number_of_characters():
    rng = np.random.default_rng(0)
    for n in (1, 2, 4):
        assert sum(a != b for a, b in zip("account9", e4.swap("account9", n, rng))) == n
