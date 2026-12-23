"""Documents and fonts for version 1.1. Files go to data/raw11 and data/fonts11 (not republished); addresses and hashes are recorded.

A file whose SHA-256 starts with 0 to 6 is for learning and tuning, 7 to f for the final test. None of them is in data/real_pdfs.json.
"""
import hashlib
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .fetch import get

RAW, LIST = Path("data/raw11"), Path("data/real_pdfs11.json")
FONTS, FONT_LIST = Path("data/fonts11"), Path("data/fonts11.json")
IRS = "f1040sc f1040se f1040sd f8949 f4868 f9465 f2553 f990 f706 f709 f8606 f5695 f8863 i941 i1065 p334 p519 p529 p544 p550 p575 p587 p596 p925 p946".split()
NIST = ["SpecialPublications/NIST.SP." + n for n in "800-34r1 800-40r4 800-41r1 800-45ver2 800-55v1 800-82r3 800-92 800-94 800-122 800-128 800-137 800-150 800-181r1 800-190".split()] + [
    "ir/2021/NIST.IR.8259B-draft", "FIPS/NIST.FIPS.202", "FIPS/NIST.FIPS.186-5"]
ARXIV = "cs.CR cs.DS math.PR physics.flu-dyn q-bio.PE econ.EM stat.ML astro-ph.SR cond-mat.soft eess.IV hep-th math.AG".split()
RFC = [2616, 5321, 6749, 7231, 8446, 9000, 9110, 9293, 791, 1034]
FAMILIES = {  # Google Fonts folders, four static faces each unless listed
    "prompt": "Prompt", "kanit": "Kanit", "courierprime": "CourierPrime", "specialelite": ["SpecialElite-Regular"], "cutivemono": ["CutiveMono-Regular"],
    "poppins": "Poppins", "lato": "Lato", "crimsontext": "CrimsonText", "ptserif": ["PT_Serif-Web-Regular", "PT_Serif-Web-Bold", "PT_Serif-Web-Italic", "PT_Serif-Web-BoldItalic"],
}


def candidates():
    out = [("irs", f"https://www.irs.gov/pub/irs-pdf/{n}.pdf") for n in IRS]
    out += [("nist", f"https://nvlpubs.nist.gov/nistpubs/{n}.pdf") for n in NIST]
    out += [("rfc", f"https://www.rfc-editor.org/rfc/rfc{n}.pdf") for n in RFC]
    for query, label in (("q=memorandum&published.lt=1975-01-01", "nasa-old"), ("q=technical&published.gte=1975-01-01&published.lt=2000-01-01", "nasa-mid")):
        for start in (0, 25, 50):
            page = json.loads(get(f"https://ntrs.nasa.gov/api/citations/search?{query}&page.size=25&page.from={start}"))
            for r in page["results"]:
                pdf = [d["links"]["pdf"] for d in r.get("downloads", []) if d.get("links", {}).get("pdf")]
                out += [(label, "https://ntrs.nasa.gov" + p) for p in pdf[:1]]
    found = json.loads(get("https://www.federalregister.gov/api/v1/documents.json?per_page=25&fields[]=pdf_url&conditions[publication_date][is]=2026-03-10"))
    out += [("fedreg", r["pdf_url"]) for r in found["results"] if r.get("pdf_url")]
    page = get("https://www.supremecourt.gov/opinions/slipopinion/24").decode("utf8", "ignore")
    out += [("scotus", "https://www.supremecourt.gov" + p) for p in list(dict.fromkeys(re.findall(r"/opinions/24pdf/[^'\"]+\.pdf", page)))[:18]]
    for cat in ARXIV:
        try:
            feed = get(f"https://export.arxiv.org/api/query?search_query=cat:{cat}&start=300&max_results=3").decode()
            out += [("arxiv", f"https://arxiv.org/pdf/{i}") for i in re.findall(r"<id>https?://arxiv.org/abs/([^<]+)</id>", feed)]
        except Exception as e:
            print("arxiv", cat, e)
        time.sleep(3)
    old = {r["url"] for r in json.loads(Path("data/real_pdfs.json").read_text())}
    return [(s, u) for s, u in dict.fromkeys(out) if u not in old]


def fetch(row):
    source, url, want = row
    path = RAW / f"{source}-{hashlib.sha256(url.encode()).hexdigest()[:12]}.pdf"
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
        return dict(source=source, url=url, file=path.name, sha256=digest, bytes=path.stat().st_size)
    except Exception as e:
        print(f"skipped {url}: {e}", flush=True)


def fonts():
    FONTS.mkdir(parents=True, exist_ok=True)
    known = {r["file"]: r["sha256"] for r in json.loads(FONT_LIST.read_text())} if FONT_LIST.exists() else {}
    jobs = [(folder, f"{n}.ttf") for folder, names in FAMILIES.items()
            for n in (names if isinstance(names, list) else [f"{names}-{f}" for f in ("Regular", "Bold", "Italic", "BoldItalic")])]

    def one(job):
        url = f"https://raw.githubusercontent.com/google/fonts/main/{'apache' if job[0] == 'specialelite' else 'ofl'}/{job[0]}/{job[1]}"
        path = FONTS / job[1]
        if not path.exists():
            path.write_bytes(get(url))
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        assert known.get(job[1], digest) == digest, f"{job[1]} has changed"
        return dict(file=job[1], url=url, sha256=digest)

    with ThreadPoolExecutor(6) as pool:
        got = list(pool.map(one, jobs))
    if not known:
        FONT_LIST.write_text(json.dumps(got, indent=1) + "\n")
    print(len(got), "fonts")


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    fonts()
    known = json.loads(LIST.read_text()) if LIST.exists() else None
    rows = [(r["source"], r["url"], r["sha256"]) for r in known] if known else [(s, u, None) for s, u in candidates()]
    with ThreadPoolExecutor(6) as pool:
        arxiv = pool.submit(lambda: [fetch(r) for r in rows if r[0] == "arxiv"])
        got = [g for g in list(pool.map(fetch, [r for r in rows if r[0] != "arxiv"])) + arxiv.result() if g]
    if not known:
        seen, unique = {r["sha256"] for r in json.loads(Path("data/real_pdfs.json").read_text())}, []
        for g in got:
            if g["sha256"] not in seen:
                seen.add(g["sha256"])
                unique.append(g)
        LIST.write_text(json.dumps(unique, indent=1) + "\n")
        got = unique
    print(f"{len(got)} of {len(rows)} files, {sum(g['bytes'] for g in got) / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
