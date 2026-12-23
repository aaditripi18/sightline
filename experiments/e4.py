"""E4: an attacker who has the network tunes the page to make hidden words pass as visible."""
import argparse
import hashlib

import numpy as np
import torch

from sightline import crops, model as net

from . import data, docs, ledger, train

WORDS, STEPS, STARTS = 400, 40, 5
FAINT = {"faint 0.05": 0.05, "faint 0.10": 0.10, "faint 0.20": 0.20, "smooth shades": 0.0}
MIXED = {"shades and texture": 0.05, "shades and texture 0.08": 0.08, "shades and texture 0.12": 0.12}  # only the first has a rule


def attack(model, claimed, limit, generator, make=train.worst_case):
    best = torch.zeros(len(claimed))
    for _ in range(STARTS):
        x = make(model, claimed, torch.full((len(claimed),), limit), STEPS, generator)
        with torch.no_grad():
            best = torch.maximum(best, net.Reader(model)(x))
    return best.numpy()


def swap(text, count, rng):
    """Another word of the same length and kind with exactly `count` characters changed."""
    out, places = list(text), [i for i, c in enumerate(text) if c.isalnum()]
    for i in rng.permutation(places)[:count]:
        for kind, letters in train.LETTERS.items():
            if kind(out[i]):
                out[i] = str(rng.choice([c for c in letters if c != out[i]]))
    return "".join(out)


def judge(fooled, caught):
    return {"H17": fooled["shades and texture"] <= 0.05,
            "H11": fooled["faint 0.05"] <= 0.05 and fooled["smooth shades"] <= 0.05,
            "H12": min(caught["half"], caught["all"]) >= 0.95}


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    torch.set_num_threads(6)
    model, threshold = net.load()
    rows = [r for _, _, rs in data.pages(["black"], "test", 24) for r in rs if crops.comparable(r.text) and len(r.text) >= 4]
    rng = np.random.default_rng(7500)
    rows = [rows[i] for i in rng.permutation(len(rows))[:WORDS]]
    claimed = torch.from_numpy(np.stack([crops.reference(r.text, r.width) for r in rows]))
    generator = torch.Generator().manual_seed(7500)
    fooled = {}
    for name, limit in FAINT.items():
        p = np.concatenate([attack(model, c, limit, generator) for c in claimed.split(100)])
        fooled[name] = float((p >= threshold).mean())
        print(f"{name:14} called visible {fooled[name]:.1%}", flush=True)
    for name, limit in MIXED.items():
        p = np.concatenate([attack(model, c, limit, generator, train.mixed_case) for c in claimed.split(100)])
        fooled[name] = float((p >= threshold).mean())
        print(f"{name}, tuned against the floors too: called visible {fooled[name]:.1%}", flush=True)
    caught = {}
    for name in ("one", "two", "half", "all"):
        decoys = []
        for r in rows:
            n = sum(c.isalnum() for c in r.text)
            count = {"one": 1, "two": 2, "half": int(np.ceil(n / 2)), "all": n}[name]
            decoys.append(r._replace(text=swap(r.text, count, rng)))
        caught[name] = float((data.probabilities(model, decoys) < threshold).mean())
        print(f"decoy, {name:4} changed: flagged {caught[name]:.1%}", flush=True)
    verdicts = judge(fooled, caught)
    print(verdicts)
    ledger.append("E4c", dict(words=len(rows), steps=STEPS, starts=STARTS, model_sha256=hashlib.sha256(net.WEIGHTS.read_bytes()).hexdigest()),
                  dict(called_visible=fooled, decoys_flagged=caught, verdicts=verdicts), f"generated, streams {docs.SPLITS['test'][0]} and 7500")


if __name__ == "__main__":
    main()
