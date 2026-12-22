import numpy as np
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
    assert all(e1.judge(good, rules, 0.01).values())
    assert not e1.judge({**good, "tiny": 0.949}, rules, 0.0)["H1"]
    assert not e1.judge(good, good, 0.011)["H2"] and not e1.judge(good, good, 0)["H3"]


def test_batch_has_both_labels():
    rows = [(t, True, False, np.random.randint(0, 255, (crops.H, crops.W), np.uint8)) for t in ["alpha", "beta", "gamma"] * 20]
    x, y = train.make_batch(rows, range(60), np.random.default_rng(0))
    assert 0.2 < y.mean() < 0.8 and np.isfinite(x).all() and torch.from_numpy(x).dtype == torch.float32
