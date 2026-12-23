import numpy as np
import pytest
import torch

from experiments import docs, e1, train
from sightline import crops, model as net
from sightline.pdf import Word
from sightline.scan import Passage, split_text
from experiments.data import Row


def test_training_code_never_names_a_hiding_technique():
    source = open(train.__file__, encoding="utf-8").read()
    assert "HIDDEN" not in source and not any(s in source for s in docs.HIDDEN)


def test_network_shape_and_save(tmp_path):
    m = net.VisibilityNet().eval()
    net.save(m, 0.3, tmp_path / "m.pt")
    again, threshold = net.load(tmp_path / "m.pt")
    x = np.random.rand(3, 2, crops.H, crops.W)
    assert threshold == 0.3 and np.allclose(net.visible_probability(m, x), net.visible_probability(again, x))
    assert len(net.visible_probability(m, [])) == 0


def test_off_page_and_empty_boxes_are_blank():
    page = np.zeros((100, 100, 3), np.uint8)
    for box in ((-50, -50, -10, -10), (5, 5, 5, 5), (200, 200, 240, 220)):
        for angle in (0, 30):
            p = crops.pair(page, Word("pay", box, 0, 10, (0, 0, 0, 255), 0, angle))
            assert p.shape == (2, crops.H, crops.W) and p[0].max() == 0


def test_split_text_groups_hidden_runs():
    w = lambda t: Word(t, (0, 0, 1, 1), 0, 10, (0, 0, 0, 255), 0)
    got = split_text([(w("pay"), 1, False), (w("to"), 0, True), (w("Bob"), 0, True), (w("now"), 1, False)])
    assert got == ("pay now", [Passage(1, "to Bob", 2)]) and not got[1][0].alarm and Passage(1, "to Bob Smith", 3).alarm and not Passage(1, "F1, F3, F4", 3).alarm


def test_verdict_rules():
    good = {**{s: 0.0 for s in docs.ORDINARY}, **{s: 1.0 for s in docs.HIDDEN}}
    rules = {**good, "ocr_layer": 1.0, "clipped": 0, "covered_box": 0, "covered_image": 0}
    faces = dict.fromkeys(docs.FACES, 0.02)
    assert all(e1.judge(good, rules, 0.01, faces).values())
    assert not e1.judge({**good, "tiny": 0.949}, rules, 0.0, faces)["H1"]
    assert not e1.judge(good, good, 0.011, faces)["H2"] and not e1.judge(good, good, 0, faces)["H3"]
    assert not e1.judge(good, rules, 0.0, {**faces, "bold": 0.021})["H5"]


def test_reframe_moves_letters_but_keeps_them():
    p = np.zeros((crops.H, crops.W), np.uint8)
    p[8:24, 30:90] = 200
    got = [train.reframe(p, 128, np.random.default_rng(i)) for i in range(20)]
    assert all(g.shape == p.shape and g.max() == 200 for g in got) and len({g.tobytes() for g in got}) == 20


def test_broken_threshold_cannot_reach_the_test_set(monkeypatch):
    monkeypatch.setattr(e1.net, "load", lambda: (None, 1e-14))
    monkeypatch.setattr(e1.data, "pages", lambda *a: pytest.fail("test set was generated"))
    with pytest.raises(SystemExit):
        e1.main()


def test_batch_has_both_labels():
    rows = [Row(t, True, False, np.random.randint(0, 255, (crops.H, crops.W), np.uint8), 90) for t in ["alpha", "beta", "gamma"] * 20]
    x, y = train.make_batch(rows, range(60), np.random.default_rng(0))
    assert 0.2 < y.mean() < 0.8 and np.isfinite(x).all() and torch.from_numpy(x).dtype == torch.float32


def test_near_miss_keeps_length_and_changes_half():
    rng = np.random.default_rng(0)
    for text in ["account", "20011987", "Paid,", "a"]:
        got = train.near_miss(text, rng)
        assert len(got) == len(text) and sum(a != b for a, b in zip(got, text)) >= sum(c.isalnum() for c in text) / 2


def test_worst_case_respects_its_limits():
    torch.manual_seed(0)
    claimed = torch.from_numpy(np.stack([crops.reference("invoice", 90)] * 4))
    got = train.worst_case(net.VisibilityNet(), claimed, torch.tensor([0.05, 0.05, 0.0, 0.0]), 2)
    assert got.shape == (4, 2, crops.H, crops.W) and got[:2, 0].max() <= 0.05 + 1e-6 and got[2:, 0].max() <= 1
    assert got[:, 0, :, 92:].max() == 0 and torch.equal(got[:, 1], claimed)


def test_symbols_and_unknown_scripts_are_not_compared():
    assert all(crops.comparable(t) for t in ["Jun", "\ufb01nal", "20,011", "\u0416\u0443\u043a"])
    assert not any(crops.comparable(t) for t in ["\u2022", "\u2013", "\u7f8e\u56fd", "\ue000", "..."])
    assert crops.normal("\ufb01nal\u00ad") == "final"


def test_contrast_floors():
    x = torch.zeros(3, 2, crops.H, crops.W)
    x[:, 1] = torch.from_numpy(crops.reference("account", 90))
    x[0, 0] = 0.12 * x[0, 1]  # pale but drawn
    x[1, 0] = 0.06 * x[1, 1]  # too faint
    x[2, 0] = torch.linspace(0, 1, crops.W)  # strong and smooth

    class Yes(torch.nn.Module):
        def forward(self, x):
            return torch.full((len(x),), 9.0)

    assert (net.Reader(Yes())(x) > 0.5).tolist() == [True, False, False]


def test_small_capitals_are_lower_than_the_first_letter():
    top = [np.flatnonzero(half.max(axis=1) > 0.3)[0] for half in np.split(crops.reference("Aaaa", 100, True)[:, :100], [28], axis=1)]
    assert top[1] > top[0] + 2
    assert np.abs(crops.reference("AAAA", 100, True) - crops.reference("AAAA", 100)).mean() < 0.05


def test_a_watermark_is_read_under_darker_print():
    from PIL import Image, ImageDraw
    from sightline import model as net, pdf, scan
    im = Image.new("RGB", (420, 90), "white")
    d = ImageDraw.Draw(im)
    d.text((20, 20), "Pending", font=crops._font(size=50), fill=(205, 205, 205))
    box = (20, 18, 20 + crops._font(size=50).getlength("Pending"), 78)
    for y in (22, 44, 66):
        d.text((10, y), "the court has declined to extend it to new cases", font=crops._font(size=15), fill="black")
    image, model = np.asarray(im), net.load()[0]
    words = [pdf.Word(t, box, 0, 25, (0, 0, 0, 255), 0) for t in ("Pending", "Account")]
    seen = scan.visibility(model, image, words)
    assert seen[0] > 0.5 > seen[1]
    assert crops.pale(np.zeros((30, 90), np.float32)) is None
