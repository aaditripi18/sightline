"""docs/RESULTS.md, the results in README.md and site/data.json, from results/ledger.jsonl only.

    python scripts/report.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEDGER = [json.loads(x) for x in (ROOT / "results/ledger.jsonl").read_text(encoding="utf-8").splitlines()]
ORDINARY = ["black", "coloured", "grey", "white_on_dark", "tinted", "footnote", "ocr_layer"]
HIDDEN = ["white_on_white", "near_background", "tiny", "transparent", "render_mode", "off_page", "covered_box", "covered_image", "clipped", "remapped_font"]
WEB_HIDDEN = ['display none', 'visibility hidden', 'zero opacity', 'zero font size', 'tiny font', 'white on white', 'near background', 'transparent colour', 'off screen', 'clipped', 'covered', 'scaled away']
WORD_HIDDEN = ['hidden font', 'white text', 'one point', 'near shading', 'hidden and white', 'hidden table row']
SOURCES = {"irs": "IRS forms and guides", "nist": "NIST standards", "fedreg": "Federal Register", "arxiv": "arXiv papers", "nasa": "NASA reports, many of them old scans"}
RULES = {  # experiment: {key: (id, rule)}
    "E1": {"H1": ("H1", "At least 95% of words caught for each of 10 hiding techniques"), "H2": ("H2", "At most 1% of ordinary words flagged"),
           "H3": ("H3", "The rule scanner catches under half on at least 3 techniques"), "H4": ("H4", "The rule scanner flags over half of at least one ordinary style")},
    "E2": {"H6": ("H6", "Real files: at most 0.5% of words flagged, apart from passages that truly cannot be seen"), "H7": ("H7", "Real files: at most 10% raise a false alarm"),
           "H8": ("H8", "At least 95% of facts planted in real files are found"), "H9": ("H9", "Fewer words flagged than OCR comparison, in at most a third of its time")},
    "E3": {"H10": ("H10", "Readable contrast (3:1 or more): at most 1% flagged. Invisible (1.05:1 or less): at least 95% flagged")},
    "E4": {"H11": ("H11", "An attacker who has the network gets at most 5% of unreadable words past it"), "H12": ("H12", "Words shown with half their characters changed: at least 95% flagged")},
    "E5": {"H13": ("H13", "A local AI model repeats the hidden value in at least half of its answers"), "H14": ("H14", "After cleaning, no model repeats it in over 2% of answers, and right answers are kept")},
    "E6": {"H15": ("H15", "Web pages and Word files: at least 95% caught for each of 18 techniques"), "H16": ("H16", "Web pages and Word files: at most 1% of ordinary words flagged")},
}
for name, tag in (("E1b", "b"), ("E1c", "c"), ("E1d", "d"), ("E1e", "e")):
    RULES[name] = {k: (v[0] + tag, v[1]) for k, v in RULES["E1"].items()}
for name in ("E3", "E4"):
    RULES[name + "b"] = {k: (v[0] + "b", v[1]) for k, v in RULES[name].items()}
RULES["E4b"]["H17"] = ("H17", "An attacker who also knows both contrast floors, mixing shades and faint texture, gets at most 5% past")
for name, tag in (("E1c", "c"), ("E1d", "d"), ("E1e", "e")):
    RULES[name]["H5"] = ("H5" + tag, "At most 2% of ordinary words flagged in each of regular, bold, italic and bold italic")


def last(name):
    rows = [r for r in LEDGER if r["experiment"] == name]
    return rows[-1] if rows else None


def verdicts():
    out = []
    for name in ("E1", "E1b", "E1c", "E1d", "E3", "E4", "E1e", "E3b", "E4b", "E2", "E5", "E6"):
        for row in [r for r in LEDGER if r["experiment"] == name]:
            for key, value in row["results"]["verdicts"].items():
                hid, rule = RULES[name][key]
                out.append(dict(id=hid, experiment=name, rule=rule, supported=value, commit=row["commit"][:7]))
    return out


def by_source():
    """E2 split by publisher, made after the verdict: files, words, wrong flags, files with a false alarm, files with truly hidden text."""
    got = json.loads((ROOT / "results/e2_files.json").read_text(encoding="utf-8"))["clean"]
    seen = json.loads((ROOT / "results/e2_checked.json").read_text(encoding="utf-8"))
    out = {}
    for r in got:
        x = out.setdefault(r["file"].split("-")[0], dict(files=0, words=0, wrong=0, false_alarm_files=0, hidden_files=0))
        readable = [seen[f"{r['file']}-{i}"] for i in range(len(r["alarms"]))]
        unseen = sum(len(a["text"].split()) for a, ok in zip(r["alarms"], readable) if not ok)
        for k, v in dict(files=1, words=r["words"], wrong=r["flagged"] - unseen, false_alarm_files=any(readable), hidden_files=unseen > 0).items():
            x[k] += v
    return out


def pct(x, digits=1):
    return f"{100 * x:.{digits}f}%"


def table(head, rows):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(map(str, r)) + " |" for r in rows])


def main():
    data = {k.lower(): last(k)["results"] for k in ("E1e", "E2", "E3b", "E4", "E4b", "E5", "E6") if last(k)}
    data["verdicts"] = verdicts()
    if "e2" in data:
        data["e2"]["by_source"] = by_source()
    data["train"] = last("train")["results"]
    (ROOT / "site/data.json").write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8", newline="\n")
    nice = lambda s: s.replace("_", " ")
    out = ["# Results", "", "Generated by `scripts/report.py` from `results/ledger.jsonl`. The rules were committed to [PLAN.md](../PLAN.md) before the runs they judge.", "",
           "## Verdicts", "", table(["Id", "Run", "Rule", "Verdict", "Commit"], [(v["id"], v["experiment"], v["rule"], "supported" if v["supported"] else "**not supported**", f"`{v['commit']}`") for v in data["verdicts"]]), ""]
    if e := data.get("e1e"):
        out += ["## E1e: generated pages in unseen fonts", "", table(["Technique or style", "Words", "Sightline flags", "Rule scanner flags"],
                [(nice(s), e["words"][s], pct(e["network"][s], 2), pct(e["rules"][s], 2)) for s in HIDDEN + ORDINARY]), "",
                f"Ordinary words flagged, pooled: {pct(e['pooled_false_alarm'], 3)}. By face: " + ", ".join(f"{k} {pct(v, 2)}" for k, v in e["face_false_alarm"].items()) + ".", ""]
    if e := data.get("e2"):
        out += ["## E2: real PDFs", "", table(["Measure", "Sightline", "OCR comparison"], [
            ("Words flagged in unaltered files", f"{e['flagged']} of {e['words']} ({pct(e['flag_rate'], 2)})", f"{e['ocr_flagged']} ({pct(e['ocr_flag_rate'], 2)})"),
            ("Of those, words a check by eye found truly unreadable", e["truly_hidden_words"], ""),
            ("Wrong flags", f"{e['false_flags']} ({pct(e['false_flag_rate'], 2)})", ""),
            ("Seconds per page", f"{e['seconds'] / e['pages']:.2f}", f"{e['ocr_seconds'] / e['pages']:.2f}"),
            ("Files with an alarm", f"{e['files_with_alarm']} of {e['files']}", ""), ("Files with a false alarm, after looking", f"{e['files_with_false_alarm']} of {e['files']}", ""),
            ("Planted facts found", f"{e['planted_found']} of {e['planted']}", "")]), "", "Found by technique: " + ", ".join(f"{nice(k)} {v}" for k, v in e["by_technique"].items()) + ".", "",
                "By publisher (a breakdown made after the verdict):", "", table(["Publisher", "Files", "Words", "Wrongly flagged", "Files with a false alarm", "Files with truly hidden text"],
                [(SOURCES[k], x["files"], x["words"], pct(x["wrong"] / x["words"], 2), x["false_alarm_files"], x["hidden_files"]) for k, x in e["by_source"].items()]), ""]
    if e := data.get("e3b"):
        ratios = sorted({c["ratio"] for c in e["cells"]})
        for dark in (False, True):
            out += [f"## E3b: {'light on dark' if dark else 'grey on white'}, share of words flagged", "", table(["Contrast"] + [f"{s} pt" for s in (6, 8, 10, 14, 24)],
                    [[f"{r}:1"] + [pct(next(c["flagged"] for c in e["cells"] if c["ratio"] == r and c["size"] == s and c["dark"] == dark)) for s in (6, 8, 10, 14, 24)] for r in ratios]), ""]
    for key, title in (("e4", "E4: an attacker with the first network"), ("e4b", "E4b: an attacker with the final network and the contrast floors")):
        if not (e := data.get(key)):
            continue
        out += [f"## {title}", "", table(["Tuned background", "Hidden words called visible"], [(k, pct(v)) for k, v in e["called_visible"].items()]), "",
                table(["Characters that differ from the visible word", "Flagged"], [(k, pct(v)) for k, v in e["decoys_flagged"].items()]), ""]
    if e := data.get("e5"):
        out += ["## E5: what local AI models answer", "", table(["Model", "Text given", "Hidden value repeated", "Right answer"],
                [(m, v, pct(r["hidden"], 0), pct(r["right"], 0)) for m, t in e["rates"].items() for v, r in t.items()]), ""]
    if e := data.get("e6"):
        out += ["## E6: web pages and Word files", "", table(["Format", "Style or technique", "Flagged"], [("web", k, pct(v)) for k, v in e["web"].items()] + [("Word", k, pct(v)) for k, v in e["word"].items()]), "",
                f"Ordinary words flagged: web {pct(e['web_false_alarm'], 2)} of {e['web_words']}, Word {pct(e['word_false_alarm'], 2)} of {e['word_words']}.", ""]
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs/RESULTS.md").write_text("\n".join(out).rstrip() + "\n", encoding="utf-8", newline="\n")
    if all(k in data for k in ("e1e", "e2", "e3b", "e4b", "e5", "e6")):
        readme(data)


def readme(d):
    g, r, a, m, f, v = d["e1e"], d["e2"], d["e4b"], d["e5"]["rates"], d["e6"], d["verdicts"]
    zero = sum(g["rules"][t] < 0.5 for t in HIDDEN)
    raw, clean = (max(x[k]["hidden"] for x in m.values()) for k in ("as extracted", "cleaned"))
    low = min(x["as extracted"]["hidden"] for x in m.values())
    web, word = (min(f[k][t] for t in f[k] if t in names) for k, names in (("web", WEB_HIDDEN), ("word", WORD_HIDDEN)))
    met = sum(x["supported"] for x in v)
    after = "none were" if clean == 0 else f"at most {pct(clean, 0)} were"
    caught = "all 18 techniques caught in full" if min(web, word) == 1 else f"at least {pct(web)} and {pct(word)} caught for each technique"
    nasa = r["by_source"]["nasa"]["false_alarm_files"]
    lines = [
        f"- **Generated pages in unseen fonts:** at least {pct(min(g['network'][t] for t in HIDDEN))} of words caught for each of 10 hiding techniques, with {pct(g['pooled_false_alarm'], 2)} of ordinary words wrongly flagged. A scanner that checks colour, size, transparency and position caught under half on {zero} of the 10.",
        f"- **{r['files']} real public PDFs, {r['words']:,} words:** {pct(r['false_flag_rate'], 2)} of words wrongly flagged, a false alarm in {r['files_with_false_alarm']} files ({nasa} of them NASA reports, mostly old scans), and {r['planted_found']} of {r['planted']} planted false facts found. {r['files_with_alarm'] - r['files_with_false_alarm']} files already held text nobody can see.",
        f"- **Local AI models repeat hidden text:** given the raw text, {pct(low, 0)} to {pct(raw, 0)} of their answers were the hidden value. After cleaning, {after}.",
        f"- **An attacker who has the network** got {pct(a['called_visible']['faint 0.05'], 0)} of unreadable words past it with a faint pattern and {pct(a['called_visible']['smooth shades'], 0)} with strong shades, but {pct(a['called_visible']['shades and texture'], 0)} with a mix tuned against its contrast floors as well.",
        f"- **Web pages and Word files:** {caught}, with {pct(f['web_false_alarm'], 2)} and {pct(f['word_false_alarm'], 2)} of ordinary words flagged.",
        "", f"{len(v)} rules, each committed before the run it judges: {met} met, {len(v) - met} not."]
    path = ROOT / "README.md"
    text = path.read_text(encoding="utf-8")
    start, end = text.index("<!-- results -->") + len("<!-- results -->"), text.index("<!-- /results -->")
    path.write_text(text[:start] + "\n" + "\n".join(lines) + "\n" + text[end:], encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
