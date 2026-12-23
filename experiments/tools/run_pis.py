"""Andy8647/pdf-injection-scanner, default settings. Its hidden-text findings count, its phrase matches do not."""
import sys, json, time
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, sys.argv[1])
import pdfplumber
from pdf_injection_scanner import scanner


def one(path):
    t = time.perf_counter()
    try:
        with pdfplumber.open(path) as doc:
            found = scanner.deduplicate([f for i, p in enumerate(doc.pages, 1) for f in scanner.scan_page(p, i)])
    except Exception as e:
        return dict(file=path, seconds=time.perf_counter() - t, error=repr(e)[:200], findings=[])
    return dict(file=path, seconds=time.perf_counter() - t,
                findings=[dict(text=f.content, severity=f.severity, kind=f.finding_type, page=f.page) for f in found if f.severity == "high"])


if __name__ == "__main__":
    with ProcessPoolExecutor(3) as pool, open(sys.argv[3], "w", encoding="utf-8") as out:
        for r in pool.map(one, json.load(open(sys.argv[2]))):
            out.write(json.dumps(r) + "\n")
