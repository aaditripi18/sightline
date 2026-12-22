"""E1d: score the held-out test documents once and judge H1-H5 as written in PLAN.md."""
import hashlib
import json

import numpy as np

from sightline import model as net

from . import data, docs, ledger

PER_STYLE = 60  # five pages per test font
MIN_THRESHOLD = 0.05  # below this the network rejects ordinary dev words: do not spend the test set


def judge(net_rate, rule_rate, pooled, face_rate):
    return {
        "H1": all(net_rate[s] >= 0.95 for s in docs.HIDDEN),
        "H2": pooled <= 0.01,
        "H3": sum(rule_rate[s] < 0.5 for s in docs.HIDDEN) >= 3,
        "H4": any(rule_rate[s] > 0.5 for s in docs.ORDINARY),
        "H5": all(r <= 0.02 for r in face_rate.values()),
    }


def main():
    model, threshold = net.load()
    if threshold < MIN_THRESHOLD:
        raise SystemExit(f"dev gate failed: threshold {threshold:.3g}")
    got = data.pages(docs.ORDINARY + docs.HIDDEN, "test", PER_STYLE)
    net_rate, rule_rate, count, flags = {}, {}, {}, {}
    for s in docs.ORDINARY + docs.HIDDEN:
        rows = [r for style, _, rs in got if style == s for r in rs if r.in_block]
        assert rows, f"no words extracted for {s}"
        flags[s] = data.probabilities(model, rows) < threshold
        net_rate[s], rule_rate[s], count[s] = float(flags[s].mean()), float(np.mean([r.rule for r in rows])), len(rows)
    pooled = float(np.concatenate([flags[s] for s in docs.ORDINARY]).mean())
    faces = {f: [] for f in docs.FACES}
    for i, (style, _, rs) in enumerate(got):  # pages come back in order, PER_STYLE per style
        if style in docs.ORDINARY:
            faces[docs.FACES[i % PER_STYLE % len(docs.SPLITS["test"][1]) % 4]] += [r for r in rs if r.in_block]
    face_rate = {f: float((data.probabilities(model, rs) < threshold).mean()) for f, rs in faces.items()}
    verdicts = judge(net_rate, rule_rate, pooled, face_rate)
    for s in net_rate:
        print(f"{'hidden  ' if s in docs.HIDDEN else 'ordinary'} {s:16} n={count[s]:5} flagged: network {net_rate[s]:7.2%}  rules {rule_rate[s]:7.2%}")
    print("false alarms by face", {f: f"{r:.2%}" for f, r in face_rate.items()})
    print(f"pooled false alarms {pooled:.3%}\n{json.dumps(verdicts)}")
    ledger.append("E1d", dict(per_style=PER_STYLE, threshold=threshold, model_sha256=hashlib.sha256(net.WEIGHTS.read_bytes()).hexdigest()),
                  dict(network=net_rate, rules=rule_rate, words=count, pooled_false_alarm=pooled, face_false_alarm=face_rate, verdicts=verdicts),
                  hashlib.sha256("".join(h for _, h, _ in got).encode()).hexdigest())


if __name__ == "__main__":
    main()
