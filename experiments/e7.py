"""E7 and E8: the held-out files of 1.1, Sightline and published tools side by side, as written in PLAN.md.

prepare   cut every test file to its first pages, and make the copy with a planted fact
          then run the tools (experiments/tools/*.py) and `python -m experiments.compare sightline data/compare/test`
sheets    pictures of every alarm of every tool, mixed, without the tool's name -> results/e7_alarms (ignored)
judge     reads results/e7_checked.json (passage number: can any of it be read there?) and records the verdicts
"""
import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from sightline import crops, model as net, pdf

from . import compare, data, docs, ledger

FOLDER, OUT = Path("data/compare/test"), Path("results/e7_alarms")
TOOLS = ["sightline", "odl", "pdfscan", "htd", "pis", "phantomlint"]


def quiet(f):
    """A finding the tool itself marks as harmless."""
    return f["severity"].lower() in ("info", "low")


def plain(t):
    return "".join(c for c in crops.normal(t).casefold() if c.isalnum())


def locate(words, text):
    """The stretch of page words that best matches the passage: its boxes, or None."""
    want = [w for w in map(plain, text.split()) if w]
    have = [plain(w.text) for w in words]
    if not want or not have:
        return None
    need, n = Counter(want), min(max(len(want), 1), len(have))
    hits = np.array([h in need and h != "" for h in have], float)
    score = np.convolve(hits, np.ones(n), "valid")
    i = int(score.argmax())
    return (score[i] / len(want), [w for w, k in zip(words[i:i + n], hits[i:i + n]) if k])


def load():
    files = [g for g in json.loads((FOLDER / "files.json").read_text(encoding="utf-8")) if "skipped" not in g]
    got = {t: {"/".join(Path(r["file"]).parts[-2:]): r for r in map(json.loads, open(FOLDER / f"{t}.jsonl", encoding="utf-8"))} for t in TOOLS}
    return files, got


def passages(files, got):
    """{file: {passage text: [tools]}} of every alarm, equal ones merged."""
    out = {}
    for g in files:
        mine = {}
        for t in TOOLS:
            found = [f for f in got[t][f"clean/{g['file']}.pdf"]["findings"] if not quiet(f)]
            texts = [(f["page"], f["text"]) for f in found if f["severity"] == "alarm"] if t == "sightline" else compare.alarms(found)
            for page, text in texts:
                mine.setdefault((page or 0, " ".join(text.split())), []).append(t)
        out[g["file"]] = mine
    return out


def sheets():
    OUT.mkdir(parents=True, exist_ok=True)
    files, got = load()
    index, tiles = [], []
    for name, mine in passages(files, got).items():
        if not mine:
            continue
        pages = list(pdf.read(FOLDER / "clean" / f"{name}.pdf"))
        for (page, text), tools in mine.items():
            best = max(((locate(ws, text) or (0, [])) + (i,) for i, (_, ws) in enumerate(pages) if not page or i == page - 1), key=lambda b: b[0], default=(0, [], 0))
            image, boxes = pages[best[2]][0], best[1]
            tile = None
            if boxes:
                x0, y0 = min(w.box[0] for w in boxes), min(w.box[1] for w in boxes)
                x1, y1 = max(w.box[2] for w in boxes), max(w.box[3] for w in boxes)
                h, w = image.shape[:2]
                a, b, c, d = int(max(x0 - 24, 0)), int(max(y0 - 16, 0)), int(min(x1 + 24, w)), int(min(y1 + 16, h))
                if c - a > 4 and d - b > 4:
                    tile = Image.fromarray(image[b:d, a:c])
                    ImageDraw.Draw(tile).rectangle((x0 - a, y0 - b, x1 - a, y1 - b), outline=(255, 90, 90))
            index.append(dict(file=name, page=page, text=text, tools=tools, match=round(float(best[0]), 2)))
            tiles.append(tile)
    order = np.random.default_rng(11).permutation(len(index))
    (OUT / "index.json").write_text(json.dumps([index[i] for i in order], indent=1), encoding="utf-8")
    sheet, n = [], 0

    def flush():
        nonlocal sheet, n
        if sheet:
            total = sum(t.height + 6 for t in sheet)
            page, y = Image.new("RGB", (1250, total), "white"), 0
            for t in sheet:
                page.paste(t, (0, y))
                y += t.height + 6
            page.save(OUT / f"sheet{n:02d}.png")
            sheet, n = [], n + 1

    for k, i in enumerate(order):
        row = Image.new("RGB", (1250, 74), "white")
        d = ImageDraw.Draw(row)
        t = tiles[i]
        if t is None:
            d.text((5, 25), "(outside the page, or not found)", fill="grey")
        else:
            s = min(1, 700 / t.width, 72 / t.height)
            row.paste(t.resize((max(1, int(t.width * s)), max(1, int(t.height * s)))), (0, 0))
        d.text((710, 4), f"#{k}  match {index[i]['match']}", fill="blue")
        d.text((710, 22), "\n".join(re.findall(r".{1,85}", index[i]["text"].encode("ascii", "replace").decode()[:240])), fill="black")
        sheet.append(row)
        if len(sheet) == 24:
            flush()
    flush()
    print(len(index), "passages on", n, "sheets")


def summary(files, got, checked, index):
    readable = {(r["file"], r["page"], r["text"]): checked[str(k)] for k, r in enumerate(index)}
    alarms, words, out = passages(files, got), sum(g["words"] for g in files), {}
    for t in TOOLS:
        by, false, any_alarm = {x: [] for x in docs.HIDDEN}, [], []
        for g in files:
            reported = Counter(" ".join(f["text"] for f in got[t][f"planted/{g['file']}.pdf"]["findings"]).split())
            want = g["planted"].split()
            by[g["technique"]].append(sum(reported[w] > 0 for w in want) >= len(want) / 2)
            mine = [k for k, tools in alarms[g["file"]].items() if t in tools]
            any_alarm += [g["file"]] * bool(mine)
            false += [g["file"]] * any(readable[(g["file"], *k)] for k in mine)
        flagged = sum(len(f["text"].split()) for g in files for f in got[t][f"clean/{g['file']}.pdf"]["findings"] if not quiet(f))
        hidden = sum(len(k[1].split()) for g in files for k, tools in alarms[g["file"]].items() if t in tools and not readable[(g["file"], *k)])
        out[t] = dict(found=sum(map(sum, by.values())), planted=len(files), by_technique={x: f"{sum(v)}/{len(v)}" for x, v in by.items()},
                      files_with_alarm=len(any_alarm), files_with_false_alarm=len(false), false_alarm_files=sorted(false), flagged_words=flagged,
                      truly_hidden_words=hidden, false_flag_rate=max(flagged - hidden, 0) / words, errors=sum("error" in r for r in got[t].values()),
                      seconds=round(sum(r["seconds"] for r in got[t].values()), 1))
    return out, words


def judge(r, files):
    me, others = r["sightline"], [v for k, v in r.items() if k != "sightline"]
    return {"H6": me["false_flag_rate"] <= 0.005, "H7": me["files_with_false_alarm"] / files <= 0.10, "H8": me["found"] / files >= 0.95,
            "H18": all(me["found"] > o["found"] for o in others),
            "H19": all(o["files_with_false_alarm"] >= me["files_with_false_alarm"] for o in others if o["found"] / files >= 0.85)}


def main():
    a = argparse.ArgumentParser()
    a.add_argument("what", choices=["prepare", "sheets", "judge"])
    what = a.parse_args().what
    if what == "prepare":
        listed = json.loads(Path("data/real_pdfs11.json").read_text())
        compare.prepare(["data/raw11/" + r["file"] for r in listed if data.split11(r["sha256"]) == "test"], FOLDER)
    elif what == "sheets":
        sheets()
    else:
        files, got = load()
        index = json.loads((OUT / "index.json").read_text(encoding="utf-8"))
        checked = json.loads(Path("results/e7_checked.json").read_text())
        r, words = summary(files, got, checked, index)
        source = {}
        for g in files:
            s = source.setdefault(re.sub(r"-[0-9a-f]+$", "", g["file"]), dict(files=0, words=0, **{t: 0 for t in TOOLS}))
            s["files"] += 1
            s["words"] += g["words"]
            for t in TOOLS:
                s[t] += g["file"] in r[t]["false_alarm_files"]
        result = dict(files=len(files), words=words, tools=r, false_alarm_files_by_source=source, passages_checked=len(index), verdicts=judge(r, len(files)))
        print(json.dumps(result, indent=1))
        ledger.append("E7", dict(pages=compare.PAGES, threshold=net.load()[1], model_sha256=hashlib.sha256(net.WEIGHTS.read_bytes()).hexdigest()),
                      result, hashlib.sha256((FOLDER / "files.json").read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
