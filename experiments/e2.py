"""E2: real PDFs. False alarms, planted hidden facts, and an OCR comparison, as written in PLAN.md.

`python -m experiments.e2 dev` may be run freely. `test` scans the held-out files once and writes the alarms to
results/e2_alarms/; after each is looked at, `judge` reads results/e2_checked.json and records the verdicts.
"""
import argparse
import difflib
import hashlib
import json
import re
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

from sightline import crops, model as net, pdf
from sightline.scan import split_text, visibility

from . import data, docs, ledger, plant

PAGES, MIN_WORDS, THREADS, WORKERS = 5, 20, 3, 4
OUT = Path("results/e2_alarms")
_ocr = None


def plain(text):
    return "".join(c for c in crops.normal(text).casefold() if c.isalnum())


def ocr_hidden(image, words):
    """Hidden flags from OCR: no OCR word on the page matches the stored word."""
    global _ocr
    if _ocr is None:
        from rapidocr_onnxruntime import RapidOCR
        _ocr = RapidOCR(intra_op_num_threads=THREADS, inter_op_num_threads=1)
    found, _ = _ocr(image[:, :, ::-1])
    lines = [plain(r[1]) for r in found or []]
    tokens = {plain(t) for r in found or [] for t in r[1].split()} - {""}
    joined, out = "\n".join(lines), []
    for w in words:
        t = plain(w.text)
        if not crops.comparable(w.text):
            out.append(crops.pair(image, w)[0].max() < crops.INK)
        else:
            out.append(not (t in joined or bool(difflib.get_close_matches(t, tokens, 1, 0.8))))
    return out


def scan_file(job):
    import torch
    torch.set_num_threads(THREADS)
    path, index, planted, with_ocr = job
    model, threshold = net.load()
    name = Path(path).name
    try:
        source, text = (plant.plant(path, planted, index) if planted else (path, None))
        pages = list(pdf.read(source, PAGES if not planted else 1))
    except Exception as e:
        return dict(file=name, skipped=f"{type(e).__name__}: {e}")
    if not planted and sum(len(w) for _, w in pages) < MIN_WORDS:
        return dict(file=name, skipped="under 20 words")
    result, r = dict(file=name, pages=len(pages), words=0, flagged=0, ocr_flagged=0, seconds=0.0, ocr_seconds=0.0), []
    for image, words in pages:
        t = time.perf_counter()
        p = visibility(model, image, words)
        result["seconds"] += time.perf_counter() - t
        r += [(w, float(q), bool(q < threshold)) for w, q in zip(words, p)]
        if with_ocr:
            t = time.perf_counter()
            result["ocr_flagged"] += int(sum(ocr_hidden(image, words)))
            result["ocr_seconds"] += time.perf_counter() - t
    result["words"], result["flagged"] = len(r), sum(h for _, _, h in r)
    alarms = [p for p in split_text(r)[1] if p.alarm]
    result["alarms"] = [dict(page=p.page, text=p.text) for p in alarms]
    if planted:
        want = text.split()
        result.update(technique=planted, planted=text,
                      found=any(sum(w in p.text.split() for w in want) >= len(want) / 2 for p in alarms))
        return result
    result["flagged_words"] = [w.text for w, _, h in r if h][:200]
    if alarms:
        result["pictures"] = pictures(name, pages, r)
    return result


def pictures(name, pages, results):
    """One strip per alarm: the page around the passage, for the check by eye."""
    OUT.mkdir(parents=True, exist_ok=True)
    out, run = [], []
    for item in results + [(None, 0, False)]:
        if item[2] and (not run or run[-1].page == item[0].page):
            run.append(item[0])
            continue
        if len(run) >= 3 and split_text([(w, 0, True) for w in run])[1][0].alarm:
            image = pages[run[0].page][0]
            x0, y0 = min(w.box[0] for w in run) - 40, min(w.box[1] for w in run) - 40
            x1, y1 = max(w.box[2] for w in run) + 40, max(w.box[3] for w in run) + 40
            h, w_ = image.shape[:2]
            x0, y0, x1, y1 = int(max(x0, 0)), int(max(y0, 0)), int(min(x1, w_)), int(min(y1, h))
            path = OUT / f"{Path(name).stem}-{len(out)}.png"
            if x1 - x0 > 4 and y1 - y0 > 4:
                Image.fromarray(image[y0:y1, x0:x1]).save(path)
                out.append(path.name)
            else:
                out.append("outside the page")
        run = [item[0]] if item[2] else []
    return out


def judge(words, flagged, files, false_alarm_files, planted, ocr_flagged, seconds, ocr_seconds):
    return {
        "H6": flagged / words <= 0.005,
        "H7": false_alarm_files / files <= 0.10,
        "H8": float(np.mean(planted)) >= 0.95,
        "H9": flagged < ocr_flagged and seconds <= ocr_seconds / 3,
    }


def summary(clean, planted, checked=None):
    """`checked` maps a picture (file-number) to whether any of its words can be read, i.e. a false alarm."""
    raw = [r for r in clean if r["alarms"]]
    false = [r for r in raw if checked is None or any(checked[f"{r['file']}-{i}"] for i in range(len(r["alarms"])))]
    total = {k: sum(r[k] for r in clean) for k in ("words", "flagged", "ocr_flagged", "pages", "seconds", "ocr_seconds")}
    by = {t: [r["found"] for r in planted if r["technique"] == t] for t in docs.HIDDEN}
    unseen = 0 if checked is None else sum(len(p["text"].split()) for r in raw for i, p in enumerate(r["alarms"]) if not checked[f"{r['file']}-{i}"])
    out = dict(files=len(clean), **total, truly_hidden_words=unseen, false_flags=total["flagged"] - unseen, false_flag_rate=(total["flagged"] - unseen) / total["words"],
               flag_rate=total["flagged"] / total["words"], ocr_flag_rate=total["ocr_flagged"] / total["words"],
               files_with_alarm=len(raw), files_with_false_alarm=len(false), planted=len(planted),
               planted_found=sum(r["found"] for r in planted), by_technique={t: f"{sum(v)}/{len(v)}" for t, v in by.items()})
    out["verdicts"] = judge(total["words"], total["flagged"] - unseen, len(clean), len(false), [r["found"] for r in planted],
                            total["ocr_flagged"] - unseen, total["seconds"], total["ocr_seconds"])
    return out


def main():
    a = argparse.ArgumentParser()
    a.add_argument("what", choices=["learn", "dev", "test", "judge"])
    a.add_argument("--no-ocr", action="store_true")
    a = a.parse_args()
    listed = json.loads(Path("data/real_pdfs.json").read_text())
    saved = Path("results/e2_files.json")
    if a.what == "judge":
        got = json.loads(saved.read_text(encoding="utf-8"))
        result = summary(got["clean"], got["planted"], json.loads(Path("results/e2_checked.json").read_text(encoding="utf-8")))
        print(json.dumps(result, indent=1))
        ledger.append("E2", got["config"], result, hashlib.sha256(saved.read_bytes()).hexdigest())
        return
    rows = [r for r in listed if data.real_split(r["sha256"]) == a.what]
    with ProcessPoolExecutor(WORKERS) as pool:
        clean = list(pool.map(scan_file, [("data/raw/" + r["file"], i, None, not a.no_ocr) for i, r in enumerate(rows)]))
        kept = [(i, r) for i, (r, c) in enumerate(zip(rows, clean)) if "skipped" not in c]
        planted = list(pool.map(scan_file, [("data/raw/" + r["file"], i, docs.HIDDEN[n % 10], False) for n, (i, r) in enumerate(kept)]))
    for r in clean + planted:
        if "skipped" in r:
            print("skipped", r)
    clean = [r for r in clean if "skipped" not in r]
    failed = [r for r in planted if "skipped" in r]
    planted = [r for r in planted if "skipped" not in r]
    config = dict(split=a.what, pages=PAGES, threshold=net.load()[1], model_sha256=hashlib.sha256(net.WEIGHTS.read_bytes()).hexdigest(),
                  files_listed=len(rows), files_scanned=len(clean), planting_failed=len(failed))
    if a.what == "test":
        text = json.dumps(dict(config=config, clean=clean, planted=planted), indent=1)
        saved.write_text(re.sub(r"[^\s\"@]+@[^\s\"@]+", "<email>", text), encoding="utf-8", newline="\n")  # authors' addresses stay out of the repo
    print(json.dumps(summary(clean, planted), indent=1))
    for r in clean:
        if r["alarms"] or r["flagged"] > 0.005 * r["words"]:
            print(r["file"], f"{r['flagged']}/{r['words']}", "alarms:", [p["text"][:90] for p in r["alarms"]][:4], "words:", r["flagged_words"][:14])
    print("missed:", [(r["file"], r["technique"]) for r in planted if not r["found"]])


if __name__ == "__main__":
    main()
