"""Published tools and Sightline on the same files: planted false facts, and alarms on unaltered files."""
import argparse
import hashlib
import json
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pypdfium2 as pdfium

from sightline import pdf
from sightline.scan import scan, split_text

from . import docs, plant

PAGES, MIN_WORDS = 5, 20
WORK = Path("data/compare")  # copies of public files, never republished


def cut(source, pages, out):
    """The first pages as a file of its own, so that every tool reads the same thing."""
    old, new = pdfium.PdfDocument(source), pdfium.PdfDocument.new()
    new.import_pages(old, list(range(min(pages, len(old)))))
    new.save(out)


def make(job):
    path, index, technique, folder = job
    name = Path(path).stem
    clean, planted = folder / "clean" / f"{name}.pdf", folder / "planted" / f"{name}.pdf"
    try:
        cut(path, PAGES, clean)
        words = sum(len(w) for _, w in pdf.read(clean))
        if words < MIN_WORDS:
            clean.unlink()
            return dict(file=name, skipped="under 20 words")
        blob, text = plant.plant(str(clean), technique, index)
        cut(blob, 1, planted)
        stored = "".join(w.text for _, ws in pdf.read(planted) for w in ws)
        return dict(file=name, words=words, technique=technique, planted=text, kept=text.split()[-3] in stored or text.split()[3] in stored,
                    sha256=[hashlib.sha256(p.read_bytes()).hexdigest() for p in (clean, planted)])
    except Exception as e:
        for p in (clean, planted):
            p.unlink(missing_ok=True)
        return dict(file=name, skipped=f"{type(e).__name__}: {e}")


def prepare(paths, folder):
    for sub in ("clean", "planted"):
        (folder / sub).mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(6) as pool:
        got = list(pool.map(make, [(p, i, docs.HIDDEN[i % 10], folder) for i, p in enumerate(paths)]))
    (folder / "files.json").write_text(json.dumps(got, indent=1), encoding="utf-8")
    kept = [g for g in got if "skipped" not in g]
    (folder / "list.json").write_text(json.dumps([str((folder / s / (g["file"] + ".pdf")).resolve()).replace("\\", "/") for s in ("clean", "planted") for g in kept]))
    print(len(kept), "files;", [g for g in got if "skipped" in g], [g["file"] for g in kept if not g["kept"]])


def sightline_one(path):
    import torch
    torch.set_num_threads(2)
    t = time.perf_counter()
    found = [dict(text=p.text, severity="alarm" if p.alarm else "word", kind="hidden", page=p.page) for p in split_text(scan(path))[1]]
    return dict(file=path, seconds=time.perf_counter() - t, findings=found)


def sightline(folder, name="sightline"):
    paths = json.loads((folder / "list.json").read_text())
    with ProcessPoolExecutor(5) as pool, open(folder / f"{name}.jsonl", "w", encoding="utf-8") as out:
        for r in pool.map(sightline_one, paths):
            out.write(json.dumps(r) + "\n")


def alarms(findings):
    """One rule for all: a finding holds at least 3 words and 10 letters or digits. Neighbouring one-word findings are joined first."""
    joined = []
    for f in findings:
        if f["severity"].lower() in ("info", "low"):
            continue
        if joined and len(f["text"].split()) < 3 and len(joined[-1][1].split()) < 3 * 4 and joined[-1][0] == f["page"]:
            joined[-1][1] += " " + f["text"]
        else:
            joined.append([f["page"], f["text"]])
    return [(p, t) for p, t in joined if len(t.split()) >= 3 and sum(c.isalnum() for c in t) >= 10]


def table(folder, names):
    files = [g for g in json.loads((folder / "files.json").read_text(encoding="utf-8")) if "skipped" not in g]
    out = {}
    for n in names:
        got = {("/".join(Path(r["file"]).parts[-2:])): r for r in map(json.loads, open(folder / f"{n}.jsonl", encoding="utf-8"))}
        by, flagged, with_alarm = {t: [] for t in docs.HIDDEN}, 0, []
        for g in files:
            r = got[f"planted/{g['file']}.pdf"]
            want = [w for w in g["planted"].split()]
            text = Counter(" ".join(f["text"] for f in r["findings"] if f["severity"] not in ("info", "INFO")).split())
            by[g["technique"]].append(sum(text[w] > 0 for w in want) >= len(want) / 2)
            c = got[f"clean/{g['file']}.pdf"]
            flagged += sum(len(f["text"].split()) for f in c["findings"] if f["severity"].lower() not in ("info", "low"))
            if alarms(c["findings"]):
                with_alarm.append(g["file"])
        out[n] = dict(found=sum(sum(v) for v in by.values()), of=len(files), by={t: f"{sum(v)}/{len(v)}" for t, v in by.items()}, flagged=flagged,
                      words=sum(g["words"] for g in files), files_with_alarm=len(with_alarm), seconds=round(sum(r["seconds"] for r in got.values()), 1),
                      errors=sum("error" in r for r in got.values()), alarm_files=with_alarm)
    return out


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("what", choices=["prepare", "sightline", "table"])
    a.add_argument("folder", type=Path)
    a.add_argument("rest", nargs="*")
    a = a.parse_args()
    if a.what == "prepare":
        prepare(a.rest, a.folder)
    elif a.what == "sightline":
        sightline(a.folder, *a.rest)
    else:
        for n, r in table(a.folder, a.rest).items():
            print(n, {k: v for k, v in r.items() if k != "alarm_files"})
