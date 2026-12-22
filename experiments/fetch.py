"""Download public PDFs for E2 into data/raw (not republished) and record URL and SHA-256 in data/real_pdfs.json.

With a recorded list, `python -m experiments.fetch` downloads the same files again and checks each hash.
"""
import hashlib
import json
import re
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RAW, LIST = Path("data/raw"), Path("data/real_pdfs.json")
MAX_BYTES = 15_000_000
IRS = "fw9 fw4 f1040 f1040es f941 f1065 f1120 f2848 f4506t f8822 f8962 fw7 fss4 f1098t f1099msc iw9 i1040gi p15 p17 p463 p501 p502 p505 p590a p970".split()
NIST = ["SpecialPublications/NIST.SP." + n for n in
        "800-63-3 800-53r5 800-171r2 800-207 800-218 800-61r2 800-37r2 800-88r1 800-115 800-145 800-30r1 800-160v1r1 1800-35".split()] + [
        "ai/NIST.AI.100-1", "ai/NIST.AI.600-1", "CSWP/NIST.CSWP.29", "ir/2022/NIST.IR.8286D", "FIPS/NIST.FIPS.197-upd1", "FIPS/NIST.FIPS.180-4"]
ARXIV = "cs.CL cs.CV math.CO physics.optics q-bio.NC econ.GN stat.ME astro-ph.GA cond-mat.mtrl-sci eess.SP hep-ph quant-ph".split()


def get(url, limit=MAX_BYTES):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; pdf-test-set/1.0)"})
    with urllib.request.urlopen(request, timeout=40) as r:
        blob = r.read(limit + 1)
    if len(blob) > limit:
        raise ValueError("too large")
    return blob


def candidates():
    out = [("irs", f"https://www.irs.gov/pub/irs-pdf/{n}.pdf") for n in IRS]
    out += [("nist", f"https://nvlpubs.nist.gov/nistpubs/{n}.pdf") for n in NIST]
    for start in (0, 25):
        page = json.loads(get(f"https://ntrs.nasa.gov/api/citations/search?q=report&page.size=25&page.from={start}"))
        for r in page["results"]:
            pdf = [d["links"]["pdf"] for d in r.get("downloads", []) if d.get("links", {}).get("pdf")]
            out += [("nasa", "https://ntrs.nasa.gov" + p) for p in pdf[:1]]
    found = json.loads(get("https://www.federalregister.gov/api/v1/documents.json?per_page=20&fields[]=pdf_url&conditions[publication_date][is]=2025-06-10"))
    out += [("fedreg", r["pdf_url"]) for r in found["results"] if r.get("pdf_url")]
    for cat in ARXIV:
        feed = get(f"https://export.arxiv.org/api/query?search_query=cat:{cat}&start=200&max_results=3").decode()
        out += [("arxiv", f"https://arxiv.org/pdf/{i}") for i in re.findall(r"<id>https?://arxiv.org/abs/([^<]+)</id>", feed)]
        time.sleep(3)
    return out


def fetch(row):
    source, url, want = row
    name = f"{source}-{hashlib.sha256(url.encode()).hexdigest()[:12]}.pdf"
    path = RAW / name
    try:
        if not path.exists():
            if source == "arxiv":
                time.sleep(3)
            blob = get(url)
            if not blob.startswith(b"%PDF"):
                raise ValueError("not a PDF")
            path.write_bytes(blob)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if want and digest != want:
            raise ValueError("the file at this address has changed")
        return dict(source=source, url=url, file=name, sha256=digest, bytes=path.stat().st_size)
    except Exception as e:
        print(f"skipped {url}: {e}", flush=True)


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    known = json.loads(LIST.read_text()) if LIST.exists() else None
    rows = [(r["source"], r["url"], r["sha256"]) for r in known] if known else [(s, u, None) for s, u in candidates()]
    slow = [r for r in rows if r[0] == "arxiv"]
    with ThreadPoolExecutor(5) as pool:  # one arXiv request at a time, a few at once elsewhere
        arxiv = pool.submit(lambda: [fetch(r) for r in slow])
        got = [g for g in list(pool.map(fetch, [r for r in rows if r[0] != "arxiv"])) + arxiv.result() if g]
    if not known:
        LIST.write_text(json.dumps(got, indent=1) + "\n")
    print(f"{len(got)} of {len(rows)} files, {sum(g['bytes'] for g in got) / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
