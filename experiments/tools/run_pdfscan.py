"""themostvexingparse/pdf-injection-scanner, default settings (no embedding model: it never decides what is hidden)."""
import sys, json, time, contextlib, io
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, sys.argv[1])
from pdfscan import __main__ as m


def one(path):
    t = time.perf_counter()
    r = m.run_worker(path, 2.0, "targeted", True, 300, m.Progress(False))
    if r.get("status") == "quarantine":
        return dict(file=path, seconds=time.perf_counter() - t, error=r.get("quarantine_reason", "")[:200], findings=[])
    m.add_visible_candidates(r)
    m.finalize(r, None)
    m.prune_visible(r)
    js = m.report.build_json(r, True)
    found = [dict(text=f.get("raw_text") or f.get("text") or "", severity=f["severity"], kind=f["category"], page=f.get("page"))
             for f in js["findings"] if f["category"] in ("hidden_text", "mismatched_text")]
    return dict(file=path, seconds=time.perf_counter() - t, findings=found)


if __name__ == "__main__":
    with ThreadPoolExecutor(5) as pool, open(sys.argv[3], "w", encoding="utf-8") as out:
        for r in pool.map(one, json.load(open(sys.argv[2]))):
            out.write(json.dumps(r) + "\n")
