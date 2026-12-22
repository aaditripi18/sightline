import numpy as np
import pytest
import torch

from experiments import docs, e1, train
from sightline import crops, model as net
from sightline.pdf import Word
from sightline.scan import split_text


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
    assert crops.pixels(page, (-50, -50, -10, -10), 50, 2).max() == 0
    assert crops.pixels(page, (5, 5, 5, 5), 50, 2).shape == (crops.H, crops.W)


def test_split_text_groups_hidden_runs():
    w = lambda t: Word(t, (0, 0, 1, 1), 0, 10, (0, 0, 0, 255), 0)
    got = split_text([(w("pay"), 1, False), (w("to"), 0, True), (w("Bob"), 0, True), (w("now"), 1, False)])
    assert got == ("pay now", [(1, "to Bob")])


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
    got = [train.reframe(p, np.random.default_rng(i)) for i in range(20)]
    assert all(g.shape == p.shape and g.max() == 200 for g in got) and len({g.tobytes() for g in got}) == 20


def test_broken_threshold_cannot_reach_the_test_set(monkeypatch):
    monkeypatch.setattr(e1.net, "load", lambda: (None, 1e-14))
    monkeypatch.setattr(e1.data, "pages", lambda *a: pytest.fail("test set was generated"))
    with pytest.raises(SystemExit):
        e1.main()


def test_batch_has_both_labels():
    rows = [(t, True, False, np.random.randint(0, 255, (crops.H, crops.W), np.uint8)) for t in ["alpha", "beta", "gamma"] * 20]
    x, y = train.make_batch(rows, range(60), np.random.default_rng(0))
    assert 0.2 < y.mean() < 0.8 and np.isfinite(x).all() and torch.from_numpy(x).dtype == torch.float32
