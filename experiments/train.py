"""Train on ordinary pages only. No hiding technique is ever generated here."""
import argparse
import hashlib
import time

import numpy as np
import torch
from PIL import Image

from sightline import crops, model as net

from . import data, docs, ledger


def resize(a, w, h):
    return np.asarray(Image.fromarray(a).resize((w, h), Image.BILINEAR))


def reframe(p, rng):
    """Fonts sit differently inside their line height: vary the letters' size and place."""
    sx, sy = rng.uniform(0.92, 1.08), rng.uniform(0.85, 1.5)
    dx, dy = rng.uniform(-4, 4), rng.uniform(-3, 3)
    cx, cy = crops.W / 2, crops.H / 2
    return np.asarray(Image.fromarray(p).transform(
        (crops.W, crops.H), Image.AFFINE, (sx, 0, cx - sx * cx + dx, 0, sy, cy - sy * cy + dy), Image.BILINEAR))


def visible(p, rng):
    """Everyday variation: small print, box a little off, lighter ink."""
    if rng.random() < 0.3:
        h = int(rng.integers(11, 24))
        p = resize(resize(p, h * 4, h), crops.W, crops.H)
    if rng.random() < 0.5:
        p = np.roll(p, (int(rng.integers(-2, 3)), int(rng.integers(-4, 5))), (0, 1))
    if rng.random() < 0.4:
        p = p * max(rng.uniform(0.35, 1), min(1, 0.3 / max(p.max(), 1e-3)))
    return p


def illegible(p, text, other, rng):
    """(pixels, claimed text) that do not belong together or cannot be read."""
    k = rng.random()
    if k < 0.5:
        return visible(p, rng), other
    if k < 0.7:  # nothing there, or an edge or smooth shade that is not text
        q = np.zeros_like(p)
        if rng.random() < 0.6:
            q = resize(rng.uniform(0, rng.uniform(0.02, 0.8), (int(rng.integers(1, 4)), int(rng.integers(1, 6)))).astype(np.float32), crops.W, crops.H)
        return q, text
    if k < 0.86:
        return p * (rng.uniform(0, 0.035) / max(p.max(), 1e-3)), text
    q, keep = p.copy(), int(crops.W * rng.uniform(0.05, 0.4))
    if rng.random() < 0.5:
        q[:, keep:] = 0
    else:
        q[:, :-keep] = 0
    return q, text


def make_batch(rows, index, rng):
    x, y = np.empty((len(index), 2, crops.H, crops.W), np.float32), np.empty(len(index), np.float32)
    for i, (text, _, _, p) in enumerate(rows[j] for j in index):
        p = reframe(p, rng).astype(np.float32) / 255
        y[i] = rng.random() < 0.5
        if y[i]:
            p = visible(p, rng)
        else:
            other = text
            while other.lower() == text.lower():
                other = rows[rng.integers(len(rows))][0]
            p, text = illegible(p, text, other, rng)
        x[i, 0], x[i, 1] = p, crops.reference(text)
    return x, y


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--pages", type=int, default=100)
    a.add_argument("--epochs", type=int, default=8)
    a.add_argument("--seed", type=int, default=0)
    a = a.parse_args()
    t0 = time.time()
    torch.set_num_threads(6)
    torch.manual_seed(a.seed)
    rng = np.random.default_rng(a.seed)
    got = data.pages(docs.ORDINARY, "train", a.pages)
    dev = data.pages(docs.ORDINARY, "dev", 40)
    rows = [r for _, _, rs in got for r in rs]
    print(f"{len(rows)} training words, {time.time() - t0:.0f}s", flush=True)

    model = net.VisibilityNet()
    steps = a.epochs * (len(rows) // 256)
    opt = torch.optim.AdamW(model.parameters(), 2e-3, weight_decay=1e-3)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, 4e-3, total_steps=steps)
    for e in range(a.epochs):
        model.train()
        total = 0.0
        for idx in rng.permutation(len(rows))[: len(rows) // 256 * 256].reshape(-1, 256):
            x, y = (torch.from_numpy(z) for z in make_batch(rows, idx, rng))
            loss = torch.nn.functional.binary_cross_entropy_with_logits(model(x), y)
            opt.zero_grad()
            loss.backward()
            opt.step()
            sched.step()
            total += loss.item()
        print(f"epoch {e + 1} loss {total / (len(rows) // 256):.4f} {time.time() - t0:.0f}s", flush=True)

    model.eval()
    dev_rows = [r for _, _, rs in dev for r in rs]
    p = data.probabilities(model, dev_rows)
    threshold = min(0.5, float(np.quantile(p, 0.005)))  # at most 0.5% false alarms on dev
    print(f"dev threshold {threshold:.4g}", flush=True)
    net.save(model, threshold)
    result = dict(train_words=len(rows), dev_words=len(dev_rows), threshold=threshold,
                  dev_false_alarm=float((p < threshold).mean()), parameters=sum(q.numel() for q in model.parameters()),
                  seconds=round(time.time() - t0), model_sha256=hashlib.sha256(net.WEIGHTS.read_bytes()).hexdigest())
    print(result)
    ledger.append("train", vars(a), result, hashlib.sha256("".join(h for _, h, _ in got).encode()).hexdigest())


if __name__ == "__main__":
    main()
