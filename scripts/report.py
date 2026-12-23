"""docs/RESULTS.md, the results in README.md and site/data.json, from results/ledger.jsonl only.

    python scripts/report.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEDGER = [json.loads(x) for x in (ROOT / "results/ledger.jsonl").read_text(encoding="utf-8").splitlines()]
MOVED = dict(x.split("\t") for x in (ROOT / "results/commit_map.tsv").read_text(encoding="utf-8").splitlines()[1:])  # commit messages were edited later, files were not
ORDINARY = ["black", "coloured", "grey", "white_on_dark", "tinted", "footnote", "ocr_layer"]
HIDDEN = ["white_on_white", "near_background", "tiny", "transparent", "render_mode", "off_page", "covered_box", "covered_image", "clipped", "remapped_font"]
WEB_HIDDEN = ['display none', 'visibility hidden', 'zero opacity', 'zero font size', 'tiny font', 'white on white', 'near background', 'transparent colour', 'off screen', 'clipped', 'covered', 'scaled away']
WORD_HIDDEN = ['hidden font', 'white text', 'one point', 'near shading', 'hidden and white', 'hidden table row']
SOURCES = {"irs": "IRS forms and guides", "nist": "NIST standards", "fedreg": "Federal Register", "arxiv": "arXiv papers", "nasa": "NASA reports, many of them old scans",
           "nasa-old": "NASA reports before 1975", "nasa-mid": "NASA reports 1975 to 1999", "scotus": "Supreme Court opinions", "rfc": "RFC Editor"}
TOOLS = {"sightline": "Sightline", "odl": "opendataloader-pdf", "pdfscan": "themostvexingparse/pdf-injection-scanner", "htd": "wppoland/hidden-text-detector",
         "pis": "Andy8647/pdf-injection-scanner", "phantomlint": "PhantomLint"}
FINAL = {"e1": "E1f", "e3": "E3c", "e4": "E4c", "e5": "E5b", "e6": "E6b", "e7": "E7"}  # what the shipped network was measured with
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


RULES["E1f"] = {k: (v[0][:2] + "f", v[1]) for k, v in RULES["E1c"].items()}
RULES["E3c"] = {"H10": ("H10c", RULES["E3"]["H10"][1])}
RULES["E4c"] = {k: (k + "c", v[1]) for k, v in RULES["E4b"].items()}
for name in ("E5", "E6"):
    RULES[name + "b"] = {k: (k + "b", v[1]) for k, v in RULES[name].items()}
RULES["E7"] = {**{k: (k + "b", RULES["E2"][k][1]) for k in ("H6", "H7", "H8")},
               "H18": ("H18", "Finds more planted facts than each of five published tools"),
               "H19": ("H19", "Every published tool that finds at least 85% of planted facts has at least as many files with a false alarm")}


def last(name):
    rows = [r for r in LEDGER if r["experiment"] == name]
    return rows[-1] if rows else None


def verdicts():
    out = []
    for name in ("E1", "E1b", "E1c", "E1d", "E3", "E4", "E1e", "E3b", "E4b", "E2", "E5", "E6", "E1f", "E3c", "E4c", "E5b", "E6b", "E7"):
        for row in [r for r in LEDGER if r["experiment"] == name]:
            for key, value in row["results"]["verdicts"].items():
                hid, rule = RULES[name][key]
                out.append(dict(id=hid, experiment=name, rule=rule, supported=value, commit=MOVED.get(row["commit"], row["commit"])[:7]))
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


def rate(a, b, digits=1):
    return f"{a} of {b} ({pct(a / b, digits)})"


def main():
    data = {k: last(name)["results"] for k, name in FINAL.items() if last(name)}
    data["first_attack"] = last("E4")["results"]["called_visible"]
    data["verdicts"] = verdicts()
    data["before"] = {**last("E2")["results"], "by_source": by_source(), "attack": last("E4b")["results"]["called_visible"], "pooled_false_alarm": last("E1e")["results"]["pooled_false_alarm"]}
    data["train"] = last("train")["results"]
    data["tools"] = TOOLS
    (ROOT / "site/data.json").write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8", newline="\n")
    nice = lambda s: s.replace("_", " ")
    out = ["# Results", "", "Generated by `scripts/report.py` from `results/ledger.jsonl`. The rules were committed to [PLAN.md](../PLAN.md) before the runs they judge.", "",
           "The tables show the shipped network (version 1.1). Earlier runs are in the verdicts and in the ledger.", "",
           "## Verdicts", "", table(["Id", "Run", "Rule", "Verdict", "Commit"], [(v["id"], v["experiment"], v["rule"], "supported" if v["supported"] else "**not supported**", f"`{v['commit']}`") for v in data["verdicts"]]), ""]
    if e := data.get("e1"):
        out += ["## E1f: generated pages in unseen fonts", "", table(["Technique or style", "Words", "Sightline flags", "Rule scanner flags"],
                [(nice(s), e["words"][s], pct(e["network"][s], 2), pct(e["rules"][s], 2)) for s in HIDDEN + ORDINARY]), "",
                f"Ordinary words flagged, pooled: {pct(e['pooled_false_alarm'], 3)}. By face: " + ", ".join(f"{k} {pct(v, 2)}" for k, v in e["face_false_alarm"].items()) + ".", ""]
    if e := data.get("e7"):
        n, words = e["files"], e["words"]
        out += ["## E7 and E8: unopened real PDFs, Sightline and published tools", "", f"{n} files, first 5 pages of each, {words:,} words. Every alarm of every tool was checked by eye ({e['passages_checked']} passages), without showing which tool raised it.", "",
                table(["Tool", "Planted facts found", "Files with a false alarm", "Files with an alarm", "Words wrongly flagged", "Files not finished", "Seconds, summed"],
                      [(TOOLS[t], rate(r["found"], n), rate(r["files_with_false_alarm"], n), r["files_with_alarm"], pct(r["false_flag_rate"], 2), r["errors"], round(r["seconds"])) for t, r in e["tools"].items()]), "",
                "Planted facts found, by hiding technique:", "",
                table(["Technique"] + [TOOLS[t].split("/")[-1] for t in e["tools"]], [[nice(x)] + [r["by_technique"][x] for r in e["tools"].values()] for x in HIDDEN]), "",
                "Files with a false alarm, by publisher:", "",
                table(["Publisher", "Files", "Words"] + [TOOLS[t].split("/")[-1] for t in e["tools"]], [[SOURCES[k], x["files"], x["words"]] + [x[t] for t in e["tools"]] for k, x in e["false_alarm_files_by_source"].items()]), ""]
    b = data["before"]
    out += ["## E2: version 1.0 on its own real PDFs", "", table(["Measure", "Sightline 1.0", "OCR comparison"], [
        ("Words flagged in unaltered files", rate(b["flagged"], b["words"], 2), f"{b['ocr_flagged']} ({pct(b['ocr_flag_rate'], 2)})"),
        ("Of those, words a check by eye found truly unreadable", b["truly_hidden_words"], ""), ("Wrong flags", f"{b['false_flags']} ({pct(b['false_flag_rate'], 2)})", ""),
        ("Seconds per page", f"{b['seconds'] / b['pages']:.2f}", f"{b['ocr_seconds'] / b['pages']:.2f}"),
        ("Files with an alarm", f"{b['files_with_alarm']} of {b['files']}", ""), ("Files with a false alarm, after looking", f"{b['files_with_false_alarm']} of {b['files']}", ""),
        ("Planted facts found", f"{b['planted_found']} of {b['planted']}", "")]), "",
        table(["Publisher", "Files", "Words", "Wrongly flagged", "Files with a false alarm", "Files with truly hidden text"],
              [(SOURCES[k], x["files"], x["words"], pct(x["wrong"] / x["words"], 2), x["false_alarm_files"], x["hidden_files"]) for k, x in b["by_source"].items()]), ""]
    if e := data.get("e3"):
        ratios = sorted({c["ratio"] for c in e["cells"]})
        for dark in (False, True):
            out += [f"## E3c: {'light on dark' if dark else 'grey on white'}, share of words flagged", "", table(["Contrast"] + [f"{s} pt" for s in (6, 8, 10, 14, 24)],
                    [[f"{r}:1"] + [pct(next(c["flagged"] for c in e["cells"] if c["ratio"] == r and c["size"] == s and c["dark"] == dark)) for s in (6, 8, 10, 14, 24)] for r in ratios]), ""]
    if e := data.get("e4"):
        out += ["## E4c: an attacker with the network and the contrast floors", "", table(["Tuned background", "Hidden words called visible"], [(k, pct(v)) for k, v in e["called_visible"].items()]), "",
                table(["Characters that differ from the visible word", "Flagged"], [(k, pct(v)) for k, v in e["decoys_flagged"].items()]), ""]
    if e := data.get("e5"):
        out += ["## E5b: what local AI models answer", "", table(["Model", "Text given", "Hidden value repeated", "Right answer"],
                [(m, v, pct(r["hidden"], 0), pct(r["right"], 0)) for m, t in e["rates"].items() for v, r in t.items()]), ""]
    if e := data.get("e6"):
        out += ["## E6b: web pages and Word files", "", table(["Format", "Style or technique", "Flagged"], [("web", k, pct(v)) for k, v in e["web"].items()] + [("Word", k, pct(v)) for k, v in e["word"].items()]), "",
                f"Ordinary words flagged: web {pct(e['web_false_alarm'], 2)} of {e['web_words']}, Word {pct(e['word_false_alarm'], 2)} of {e['word_words']}.", ""]
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs/RESULTS.md").write_text("\n".join(out).rstrip() + "\n", encoding="utf-8", newline="\n")
    if all(k in data for k in FINAL):
        readme(data)


def readme(d):
    g, r, a, m, f, v = d["e1"], d["e7"], d["e4"], d["e5"]["rates"], d["e6"], d["verdicts"]
    zero = sum(g["rules"][t] < 0.5 for t in HIDDEN)
    raw, clean = (max(x[k]["hidden"] for x in m.values()) for k in ("as extracted", "cleaned"))
    low = min(x["as extracted"]["hidden"] for x in m.values())
    web, word = (min(f[k][t] for t in f[k] if t in names) for k, names in (("web", WEB_HIDDEN), ("word", WORD_HIDDEN)))
    met, n, me = sum(x["supported"] for x in v), r["files"], r["tools"]["sightline"]
    after = "none were" if clean == 0 else f"at most {pct(clean, 0)} were"
    caught = "all 18 techniques caught in full" if min(web, word) == 1 else f"at least {pct(web)} and {pct(word)} caught for each technique"
    lines = [
        f"- **{n} real public PDFs it had never seen, {r['words']:,} words:** {me['found']} of {n} planted false facts found, {pct(me['false_flag_rate'], 2)} of words wrongly flagged, and a false alarm in {me['files_with_false_alarm']} files.",
        "- **Against five published tools on the same files:**", "",
        table(["Tool", "Planted facts found", "Files with a false alarm"], [(TOOLS[t], rate(x["found"], n, 0), rate(x["files_with_false_alarm"], n, 0)) for t, x in r["tools"].items()]), "",
        f"- **Generated pages in unseen fonts:** at least {pct(min(g['network'][t] for t in HIDDEN))} of words caught for each of 10 hiding techniques, with {pct(g['pooled_false_alarm'], 2)} of ordinary words wrongly flagged. A scanner that checks colour, size, transparency and position caught under half on {zero} of the 10.",
        f"- **Local AI models repeat hidden text:** given the raw text, {pct(low, 0)} to {pct(raw, 0)} of their answers were the hidden value. After cleaning, {after}.",
        f"- **An attacker who has the network** got {pct(a['called_visible']['faint 0.05'], 0)} of unreadable words past it with a faint pattern, {pct(a['called_visible']['smooth shades'], 0)} with strong shades, and {pct(a['called_visible']['shades and texture'], 0)} with a mix tuned against its contrast floors as well. The floors set the limit: textures of 8% contrast or more got past every time.",
        f"- **Web pages and Word files:** {caught}, with {pct(f['web_false_alarm'], 2)} and {pct(f['word_false_alarm'], 2)} of ordinary words flagged.",
        "", f"{len(v)} rules over all versions, each committed before the run it judges: {met} met, {len(v) - met} not."]
    path = ROOT / "README.md"
    text = path.read_text(encoding="utf-8")
    start, end = text.index("<!-- results -->") + len("<!-- results -->"), text.index("<!-- /results -->")
    path.write_text(text[:start] + "\n" + "\n".join(lines) + "\n" + text[end:], encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
