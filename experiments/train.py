"""Train on ordinary pages only. No hiding technique is ever generated here."""
import argparse
import hashlib
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import torch
from PIL import Image

from sightline import crops, model as net

from . import data, docs, ledger


ADVERSARIAL, STEPS = 96, 8  # extra worst-case negatives per batch of 256
LETTERS = {str.islower: "abcdefghijklmnopqrstuvwxyz", str.isupper: "ABCDEFGHIJKLMNOPQRSTUVWXYZ", str.isdigit: "0123456789"}


def resize(a, w, h):
    return np.asarray(Image.fromarray(a).resize((w, h), Image.BILINEAR))


def reframe(p, width, rng):
    """Fonts sit differently inside their line height: vary the letters' size and place."""
    sx, sy = rng.uniform(0.92, 1.08), rng.uniform(0.86, 1.3)
    dx, dy = rng.uniform(-4, 4) * width / crops.W, rng.uniform(-3, 3)
    cx, cy = width / 2, crops.H / 2
    q = np.asarray(Image.fromarray(p[:, :width]).transform(
        (width, crops.H), Image.AFFINE, (sx, 0, cx - sx * cx + dx, 0, sy, cy - sy * cy + dy), Image.BILINEAR))
    out = np.zeros_like(p)
    out[:, :width] = q
    return out


def shade(width, rng, strength):
    grid = rng.uniform(0, strength, (int(rng.integers(1, 4)), int(rng.integers(1, 6)))).astype(np.float32)
    out = np.zeros((crops.H, crops.W), np.float32)
    out[:, :width] = resize(grid, width, crops.H)
    return out


def visible(p, width, rng):
    """Everyday variation: small print, box a little off, lighter ink, ruled lines, uneven background."""
    if rng.random() < 0.3:
        h = int(rng.integers(11, 24))
        p = resize(resize(p, h * 4, h), crops.W, crops.H)
    if rng.random() < 0.15:  # a photocopy or an old scan: ragged edges, filled or broken letters, specks
        k = rng.uniform(0.45, 1)
        soft = resize(resize(p.astype(np.float32), int(k * crops.W), int(k * crops.H)), crops.W, crops.H)
        grain = resize(rng.normal(0, 1, (crops.H // 2, crops.W // 2)).astype(np.float32), crops.W, crops.H)
        p = np.zeros_like(p)
        p[:, :width] = ((soft + rng.uniform(0.02, 0.12) * grain) > rng.uniform(0.3, 0.6) * max(float(soft.max()), 0.05))[:, :width] * rng.uniform(0.5, 1)
    if rng.random() < 0.5:
        p = np.roll(p, (int(rng.integers(-2, 3)), int(rng.integers(-2, 3))), (0, 1))
    if rng.random() < 0.4:
        p = p * (np.exp(rng.uniform(np.log(0.11), 0)) / max(p.max(), 1e-3) if p.max() > 0.11 else 1)
    if rng.random() < 0.15:  # an underline, a table border or a strike-through
        p, ink = p.copy(), rng.uniform(0.2, 1)
        if rng.random() < 0.6:
            y = int(rng.integers(0, crops.H - 2))
            p[y:y + int(rng.integers(1, 3)), :width] = ink
        else:
            x = int(rng.choice([0, max(width - 2, 0)]))
            p[:, x:x + 2] = ink
    if rng.random() < 0.1:
        p = np.maximum(p, shade(width, rng, 0.25 * p.max()))
    return p


def near_miss(text, rng, least=0.4):
    """Same length and kind of characters, at least a share `least` of them changed."""
    out = list(text)
    places = [i for i, c in enumerate(text) if c.isalnum()]
    count = max(1, int(np.ceil(len(places) * rng.uniform(least, 1))))
    for i in rng.permutation(places)[:count]:
        for kind, letters in LETTERS.items():
            if kind(out[i]):
                out[i] = str(rng.choice([c for c in letters if c != out[i]]))
    return "".join(out)


def illegible(p, text, width, rows, rng):
    """(pixels, claimed text) that do not belong together or cannot be read."""
    k = rng.random()
    if k < 0.5:
        n = sum(c.isalnum() for c in text)  # links are squeezed and single letters are small: practise both on swapped letters
        other = near_miss(text, rng, 1 if n < 4 else 0.4) if rng.random() < (0.35 if n < 4 else 0.9 if n > 12 else 0.7) else text
        while other.lower() == text.lower():
            other = rows[rng.integers(len(rows))].text
        return visible(p, width, rng), other
    if k < 0.7:  # nothing there, or an edge or smooth shade that is not text
        return (shade(width, rng, rng.uniform(0.02, 0.8)) if rng.random() < 0.6 else np.zeros_like(p)), text
    if k < 0.86 or width < 40:
        return p * (rng.uniform(0, 0.035) / max(p.max(), 1e-3)), text
    q, keep = p.copy(), max(1, int(width * rng.uniform(0.05, 0.4)))
    if rng.random() < 0.5:
        q[:, keep:] = 0
    else:
        q[:, :width - keep] = 0
    return q, text


def make_batch(rows, index, rng):
    x, y = np.empty((len(index), 2, crops.H, crops.W), np.float32), np.empty(len(index), np.float32)
    for i, row in enumerate(rows[j] for j in index):
        text, width = row.text, row.width
        p = reframe(row.pixels, width, rng).astype(np.float32) / 255
        y[i] = rng.random() < 0.5
        if y[i]:
            p = visible(p, width, rng)
        else:
            p, text = illegible(p, text, width, rows, rng)
        x[i, 0], x[i, 1] = p, crops.reference(text, width)
    return x, y


def worst_case(model, claimed, faint, steps, generator=None):
    """Backgrounds tuned to be called legible though they cannot be read (projected gradient ascent).

    `faint` holds a contrast limit per word. Where it is 0 the pattern may be strong but is
    a 4 x 8 grid of smooth shades, too coarse to draw a letter.
    """
    n = len(claimed)
    columns = (claimed.amax(dim=1, keepdim=True) > 0).flip(-1).float().cummax(-1).values.flip(-1).unsqueeze(1)  # inside the word's width
    limit = faint.view(n, 1, 1, 1)
    fine = torch.rand(n, 1, crops.H, crops.W, generator=generator)
    coarse = torch.rand(n, 1, 4, 8, generator=generator)

    def draw(fine, coarse):
        smooth = torch.nn.functional.interpolate(coarse, (crops.H, crops.W), mode="bilinear")
        return torch.cat([torch.where(limit > 0, fine * limit, smooth) * columns, claimed.unsqueeze(1)], 1)

    was_training = model.training
    model.eval()
    for _ in range(steps):
        fine.requires_grad_(), coarse.requires_grad_()
        a, b = torch.autograd.grad(model(draw(fine, coarse)).sum(), (fine, coarse))
        with torch.no_grad():
            step = 2.5 / steps
            fine = (fine + step * a.sign()).clamp(0, 1)
            coarse = (coarse + step * b.sign()).clamp(0, 1)
    model.train(was_training)
    return draw(fine, coarse).detach()


def likeness(x):
    """Correlation between the fine structure of the pixels and the claimed word."""
    fine = x - torch.nn.functional.avg_pool2d(x, 9, 1, 4)
    fine = fine.flatten(2) - fine.flatten(2).mean(2, keepdim=True)
    a, b = fine[:, 0], fine[:, 1]
    return (a * b).sum(1) / (a.norm(dim=1) * b.norm(dim=1)).clamp(min=1e-6)


def mixed_case(model, claimed, limit, steps, generator=None):
    """A harder attack: smooth shades of any strength plus a fine texture of at most `limit`, tuned against the
    network and both contrast floors of the scanner together."""
    n, limit = len(claimed), limit.view(-1, 1, 1, 1)
    columns = (claimed.amax(dim=1, keepdim=True) > 0).flip(-1).float().cummax(-1).values.flip(-1).unsqueeze(1)
    parts = [torch.rand(n, 1, *size, generator=generator) for size in ((crops.H, crops.W), (4, 8), (1, 1))]

    def draw(fine, coarse, strength):
        smooth = torch.nn.functional.interpolate(coarse, (crops.H, crops.W), mode="bilinear")
        return torch.cat([(strength * smooth * (1 - limit) + fine * limit) * columns, claimed.unsqueeze(1)], 1)

    was_training = model.training
    model.eval()
    for _ in range(steps):
        parts = [p.requires_grad_() for p in parts]
        x = draw(*parts)
        local, share = net.letter_contrast(x)
        climb = model(x) - 20 * (net.SOFTEST + 0.03 - share).clamp(min=0) - 100 * (net.FAINTEST + 0.005 - local).clamp(min=0)
        grads = torch.autograd.grad(climb.sum(), parts)
        with torch.no_grad():
            parts = [(p + 2.5 / steps * g.sign()).clamp(0, 1) for p, g in zip(parts, grads)]
    model.train(was_training)
    return draw(*parts).detach()


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--pages", type=int, default=100)
    a.add_argument("--epochs", type=int, default=7)
    a.add_argument("--seed", type=int, default=0)
    a.add_argument("--start", type=Path, help="continue from these weights, at a lower rate")
    a.add_argument("--out", type=Path, default=net.WEIGHTS)
    a = a.parse_args()
    t0 = time.time()
    torch.set_num_threads(12)
    torch.manual_seed(a.seed)
    rng = np.random.default_rng(a.seed)
    pool = ThreadPoolExecutor(1)  # builds the next batch while this one trains
    got = data.pages(docs.ORDINARY, "train", a.pages)
    dev = data.pages(docs.ORDINARY, "dev", 40)
    rows = [r for _, _, rs in got for r in rs if crops.comparable(r.text)]
    real, real_hashes = data.real_rows()
    rows += real
    print(f"{len(rows)} training words, {len(real)} of them from real files, {time.time() - t0:.0f}s", flush=True)

    model = net.load(a.start)[0] if a.start else net.VisibilityNet()
    steps = a.epochs * (len(rows) // 256)
    opt = torch.optim.AdamW(model.parameters(), 2e-3, weight_decay=1e-3)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, 1.5e-3 if a.start else 4e-3, total_steps=steps)
    for e in range(a.epochs):
        model.train()
        total = 0.0
        batches = rng.permutation(len(rows))[: len(rows) // 256 * 256].reshape(-1, 256)
        ahead = [pool.submit(make_batch, rows, batches[0], np.random.default_rng([a.seed, e, 0]))]
        for i in range(len(batches)):
            if i + 1 < len(batches):
                ahead.append(pool.submit(make_batch, rows, batches[i + 1], np.random.default_rng([a.seed, e, i + 1])))
            x, y = (torch.from_numpy(z) for z in ahead.pop(0).result())
            if e or a.start:  # once the network knows something, attack it
                hard = mixed_case(model, x[:ADVERSARIAL, 1], 0.12 * torch.rand(ADVERSARIAL), STEPS)
                hard = hard[likeness(hard) < 0.35]  # a pattern that has begun to draw the word is no longer unreadable
                x, y = torch.cat([x, hard]), torch.cat([y, torch.zeros(len(hard))])
            loss = torch.nn.functional.binary_cross_entropy_with_logits(model(x), y)
            opt.zero_grad()
            loss.backward()
            opt.step()
            sched.step()
            total += loss.item()
        print(f"epoch {e + 1} loss {total / (len(rows) // 256):.4f} {time.time() - t0:.0f}s", flush=True)

    model.eval()
    dev_rows = [r for _, _, rs in dev for r in rs if crops.comparable(r.text)]
    p = data.probabilities(model, dev_rows)
    threshold = min(0.5, float(np.quantile(p, 0.005)))  # at most 0.5% false alarms on dev
    print(f"dev threshold {threshold:.4g}", flush=True)
    net.save(model, threshold, a.out)
    result = dict(train_words=len(rows), real_words=len(real), dev_words=len(dev_rows), threshold=threshold,
                  dev_false_alarm=float((p < threshold).mean()), parameters=sum(q.numel() for q in model.parameters()),
                  seconds=round(time.time() - t0), model_sha256=hashlib.sha256(a.out.read_bytes()).hexdigest())
    print(result)
    ledger.append("train", {**vars(a), "out": a.out.name, "start": a.start and hashlib.sha256(a.start.read_bytes()).hexdigest()}, result, hashlib.sha256("".join([h for _, h, _ in got] + real_hashes).encode()).hexdigest())


if __name__ == "__main__":
    main()
