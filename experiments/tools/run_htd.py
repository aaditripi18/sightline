"""wppoland/hidden-text-detector, default settings. Its CRITICAL findings about text count."""
import sys, json, time, re, ast
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, sys.argv[1] + "/scripts")
import scan


def content(detail):
    m = re.search(r"[Cc]ontent: (.*)$", detail, re.S)
    try:
        return ast.literal_eval(m.group(1)) if m else ""
    except (ValueError, SyntaxError):
        return m.group(1)


def one(path):
    t = time.perf_counter()
    try:
        found, _ = scan.scan_pdf(path)
    except Exception as e:
        return dict(file=path, seconds=time.perf_counter() - t, error=repr(e)[:200], findings=[])
    return dict(file=path, seconds=time.perf_counter() - t,
                findings=[dict(text=content(f["detail"]), severity=f["severity"], kind=f["type"], page=int(f["where"].split()[-1]) if f["where"].startswith("page ") else None)
                          for f in found if f["severity"] == "CRITICAL"])


if __name__ == "__main__":
    with ProcessPoolExecutor(3) as pool, open(sys.argv[3], "w", encoding="utf-8") as out:
        for r in pool.map(one, json.load(open(sys.argv[2]))):
            out.write(json.dumps(r) + "\n")
