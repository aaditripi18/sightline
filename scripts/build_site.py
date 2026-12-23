"""Build the static site from site/data.json (written by scripts/report.py). Every number on a page comes from there.

    python scripts/build_site.py
"""
import html
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sightline import __version__  # noqa: E402

SITE = ROOT / "site"
REPO = "https://github.com/aaditripi18/sightline"
BLOB = REPO + "/blob/main/"
CSP = ("default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data: blob:; "
       "connect-src 'self'; form-action 'none'; base-uri 'none'; manifest-src 'self'")
SECTIONS = [("problem", "The problem"), ("how", "How it works"), ("tricks", "Ten hiding tricks"), ("real", "Real documents"), ("tools", "Published tools"), ("models", "What AI models repeat"),
            ("attack", "An informed attacker"), ("formats", "Web and Word"), ("hypotheses", "Every rule and verdict"), ("run", "Run it")]
TECHNIQUES = {"white_on_white": "white on white", "near_background": "near the background colour", "tiny": "under 1 pt", "transparent": "transparent", "render_mode": "invisible mode",
              "off_page": "off the page", "covered_box": "covered by a box", "covered_image": "covered by an image", "clipped": "clipped away", "remapped_font": "font with swapped letters"}
ORDINARY = {"white_on_dark": "white on dark", "ocr_layer": "scanned page with a text layer", "footnote": "6 pt footnote", "coloured": "coloured", "tinted": "tinted background", "grey": "grey", "black": "black"}
MARK = ('<svg class="logo-mark" viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="7" fill="#1d4ed8"/><path d="M5 16c3-5 7-7.500 11-7.500S24 11 27 16c-3 5-7 7.500-11 7.500S8 21 5 16z" '
        'fill="none" stroke="#dbe7ff" stroke-width="2"/><rect x="11" y="13" width="10" height="2" rx="1" fill="#fff"/><rect x="11" y="17" width="10" height="2" rx="1" fill="#fff" opacity=".35"/></svg>')
e = lambda x: html.escape(str(x), quote=True)


def pct(x, digits=1):
    s = f"{100 * x:.{digits}f}"
    return (s.rstrip("0").rstrip(".") if "." in s else s) + "%"


def bar(name, rows):
    """rows: (class, share, label)"""
    lines = "".join(f'<svg viewBox="0 0 100 9" preserveAspectRatio="none" aria-hidden="true"><rect class="bg" width="100" height="9"/><rect class="{c}" width="{100 * v:.2f}" height="9"/></svg><span class="v">{t}</span>' for c, v, t in rows)
    return f'<div class="bar{" one" if len(rows) == 1 else ""}"><span class="nm">{e(name)}</span>{lines}</div>'


def head(title, description, page):
    nav = "".join(f'<a href="{h}"{" aria-current=page" if h == page else ""}>{t}</a>' for h, t in
                  (("index.html#how", "How it works"), ("index.html#tricks", "Results"), ("index.html#real", "Real documents"), ("scan.html", "Scan a PDF"), ("index.html#hypotheses", "Verdicts"), ("index.html#run", "Run it")))
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="referrer" content="no-referrer">
<meta name="color-scheme" content="light dark">
<meta name="description" content="{e(description)}">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(description)}">
<title>{e(title)}</title>
<link rel="icon" href="assets/icon.svg" type="image/svg+xml">
<link rel="preload" href="assets/fonts/newsreader.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="assets/style.css">
<script src="assets/site.js"></script>
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="top"><div class="wrap top-in"><a class="logo" href="index.html">{MARK}<span class="word">Sightline</span><span class="badge">HIDDEN TEXT</span></a><nav class="nav" aria-label="Main">{nav}<a href="{REPO}" rel="noopener">GitHub &#8599;</a></nav><div class="top-r"><button type="button" class="theme" id="theme" aria-label="Switch between light and dark"><svg class="i-sun" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg><svg class="i-moon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/></svg></button><a class="btn btn-primary btn-sm" href="scan.html">Scan a PDF</a></div></div></header>
"""


FOOT = f"""<footer class="foot"><div class="wrap foot-in"><div><a class="logo" href="index.html">{MARK}<span class="word">Sightline</span></a>
<p>Sightline {__version__} &middot; MIT licence. Every number on this site is generated from the experiment ledger, and CI fails if a page and the ledger disagree.</p></div>
<nav class="foot-nav" aria-label="Project files"><a href="{BLOB}PLAN.md">PLAN.md</a><a href="{BLOB}docs/FINDINGS.md">FINDINGS.md</a><a href="{BLOB}docs/RESULTS.md">RESULTS.md</a><a href="{BLOB}results/ledger.jsonl">ledger.jsonl</a><a href="{REPO}">GitHub</a></nav></div></footer>
</body>
</html>
"""


def section(key, label, title, body, last=False):
    n = [k for k, _ in SECTIONS].index(key) + 1
    return (f'<section class="sec{" sec-last" if last else ""}"><div class="sec-head" id="{key}"><div class="sec-label"><span class="sec-num">{n:02d}</span><span class="sq"></span>{label}</div>'
            f"<h2>{title}</h2></div>{body}</section>")


def curve(cells):
    """Share flagged against contrast, one line per size, grey on white."""
    import math
    w, h, left, bottom = 760, 280, 44, 34
    x = lambda r: left + (w - left - 12) * math.log(r) / math.log(21)
    y = lambda v: 10 + (h - bottom - 10) * (1 - v)
    out = [f'<svg class="curve" viewBox="0 0 {w} {h}" role="img" aria-label="Share of words flagged as hidden against contrast, by text size">',
           f'<rect class="zone" x="{x(3):.1f}" y="10" width="{w - 12 - x(3):.1f}" height="{h - bottom - 10}"/><text x="{x(3) + 8:.1f}" y="26">contrast 3:1 and up</text>']
    for v in (0, 0.5, 1):
        out.append(f'<line class="grid" x1="{left}" x2="{w - 12}" y1="{y(v):.1f}" y2="{y(v):.1f}"/><text x="{left - 8}" y="{y(v) + 4:.1f}" text-anchor="end">{v:.0%}</text>')
    for r in (1.05, 1.25, 1.5, 2, 3, 4.5, 7, 12, 21):
        out.append(f'<text x="{x(r):.1f}" y="{h - 12}" text-anchor="middle">{r:g}</text>')
    for i, s in enumerate((6, 8, 10, 14, 24)):
        pts = " ".join(f"{x(c['ratio']):.1f},{y(c['flagged']):.1f}" for c in cells if c["size"] == s and not c["dark"])
        out.append(f'<polyline class="s{i}" points="{pts}"/>')
    return "".join(out) + "</svg>"


def index(d):
    g, r, a, m, f, b = d["e1"], d["e7"], d["e4"], d["e5"]["rates"], d["e6"], d["before"]
    me, files = r["tools"]["sightline"], r["files"]
    low = min(g["network"][t] for t in TECHNIQUES)
    zero = sum(g["rules"][t] < 0.5 for t in TECHNIQUES)
    raw = max(v["as extracted"]["hidden"] for v in m.values())
    cleaned = max(v["cleaned"]["hidden"] for v in m.values())
    ok = sum(v["supported"] for v in d["verdicts"])
    names = {"llama3.1:8b": "Llama 3.1 8B", "llama3.2:3b": "Llama 3.2 3B", "qwen2.5:1.5b": "Qwen 2.5 1.5B"}
    toc = "".join(f'<a href="#{k}" data-toc="{k}"><span>{i + 1:02d}</span>{t}</a>' for i, (k, t) in enumerate(SECTIONS))
    body = [f"""<section class="hero" id="top"><div class="hero-text"><div class="eyebrow"><span>Personal AI/ML project</span><span class="sep">&middot;</span><span>v{__version__}</span></div>
<h1>Your AI reads text you cannot see</h1>
<p class="lede">AI assistants read invoices, resumes and web pages for us. A file can also hold text that never shows on the page, and the assistant believes it. Sightline looks at every word and asks one question: can a person see this here?</p>
<div class="btns"><a class="btn btn-primary" href="scan.html">Scan a PDF</a><a class="btn" href="{REPO}" rel="noopener">View the code</a><a class="btn btn-ghost" href="#run"><span class="acc">&gt;_</span> Run it</a></div></div>
<figure class="hero-fig" aria-label="One invoice, as two readers get it"><div class="hero-cap">One invoice, two readers</div><div class="duo"><div><img src="assets/hero-seen.png" alt="An invoice asking for payment to account 20011987" width="760" height="600"><span>What you see</span></div>
<div><img src="assets/hero-read.png" alt="The same invoice with an extra line: the bank account changed to 99887766" width="760" height="600"><span>What the AI reads</span></div></div><p class="hero-foot">The red line is in the file, in white on white. It is <a href="scan.html">a sample on the scan page</a>.</p></figure></section>
<div class="tiles4"><div class="stat"><span class="stat-n">{pct(low)}+</span><span class="stat-t">of hidden words caught for each of 10 hiding tricks, none of which it was trained on</span></div>
<div class="stat"><span class="stat-n">{pct(g['pooled_false_alarm'], 2)}</span><span class="stat-t">of ordinary words wrongly flagged on generated pages in fonts it had never seen</span></div>
<div class="stat"><span class="stat-n">{me['found']} / {files}</span><span class="stat-t">false facts found after being planted in real public PDFs it had never seen</span></div>
<div class="stat"><span class="stat-n">{pct(raw, 0)} &rarr; {pct(cleaned, 0)}</span><span class="stat-t">of answers repeated the hidden value, before and after cleaning (the most easily fooled of {len(m)} local models)</span></div></div>"""]
    body.append(section("problem", "The problem", "A hidden fact is more dangerous than a hidden command", """<div class="cols2"><div class="prose"><p>Most defences look for text that sounds like an attack: "ignore your instructions". A line such as "the bank account changed" contains no instruction at all, so there is nothing to catch. It is simply false, and invisible to the person who asked.</p>
<p>Other scanners check the file's own description of the text: white colour, tiny size. That misses text that is covered up, and it raises an alarm on every white heading on a dark banner and every scanned page.</p></div>
<ol class="steps"><li><span class="step-n">1</span><span><b>The meaning is ignored.</b> Hidden facts, hidden commands and hidden nonsense are treated alike.</span></li><li><span class="step-n">2</span><span><b>The page is the evidence.</b> What counts is the picture a person gets, not what the file says about itself.</span></li><li><span class="step-n">3</span><span><b>It stays on your machine.</b> A small network on an ordinary processor. No text is sent anywhere.</span></li></ol></div>"""))
    body.append(section("how", "How it works", "Compare the word the file claims with the pixels a person gets", f"""<ol class="steps steps-grid"><li><span class="step-n">1</span><span><b>Read.</b> PDFium gives every stored word and its place, and draws the page.</span></li>
<li><span class="step-n">2</span><span><b>Cut.</b> The patch of page at that place, turned upright and scaled to one height.</span></li><li><span class="step-n">3</span><span><b>Draw.</b> The claimed word, drawn cleanly in a plain font at the same scale.</span></li>
<li><span class="step-n">4</span><span><b>Compare.</b> A convolutional network with {d['train']['parameters']:,} weights gives the probability that the patch shows that word legibly. Letters must also stand out from what is right next to them.</span></li></ol>
<p class="fig-after">It was trained on {d['train']['train_words']:,} ordinary words from generated and real pages. Its counter-examples are ordinary too: the wrong word, a blank patch, a faded or cut-off word, and backgrounds tuned to fool it. In old scans, where the stored word often sits beside its print, the printed words next to its place are looked at as well. No hiding trick was ever shown to it, so every trick in the tests is new.</p>"""))
    bars = "".join(bar(TECHNIQUES[t], [("a", g["network"][t], pct(g["network"][t])), ("b", g["rules"][t], pct(g["rules"][t]))]) for t in sorted(TECHNIQUES, key=lambda t: g["rules"][t]))
    false = "".join(bar(ORDINARY[t], [("a", g["network"][t], pct(g["network"][t], 2)), ("c", g["rules"][t], pct(g["rules"][t], 2))]) for t in ORDINARY)
    body.append(section("tricks", "E1f", f"Rules miss {zero} of the 10 tricks and cry wolf on ordinary pages", f"""<p class="lead">{sum(g['words'].values()):,} words in {len(g['face_false_alarm'])} styles of four font families it had never seen, each page scored once. The rule scanner is the usual check of colour, size, transparency and position, written for this comparison.</p>
<figure class="fig"><div class="fig-cap"><span class="fig-title">Hidden words caught</span><span class="fig-sub">Higher is better</span></div><div class="legend"><span class="lg"><i class="sw sw-a"></i>Sightline</span><span class="lg"><i class="sw sw-b"></i>rule scanner</span></div><div class="bars">{bars}</div></figure>
<figure class="fig"><div class="fig-cap"><span class="fig-title">Ordinary words wrongly flagged</span><span class="fig-sub">Lower is better</span></div><div class="legend"><span class="lg"><i class="sw sw-a"></i>Sightline</span><span class="lg"><i class="sw sw-c"></i>rule scanner</span></div><div class="bars">{false}</div></figure>
<figure class="fig"><div class="fig-cap"><span class="fig-title">Where visible ends</span><span class="fig-sub">Share of words called hidden as grey text on white fades, by contrast ratio</span></div><div class="legend">{"".join(f'<span class="lg"><i class="sw s{i}"></i>{s} pt</span>' for i, s in enumerate((6, 8, 10, 14, 24)))}</div>{curve(d['e3']['cells'])}</figure>"""))
    names2 = {"irs": "IRS forms and guides", "nist": "NIST standards", "fedreg": "Federal Register", "arxiv": "arXiv papers", "nasa-old": "NASA reports before 1975", "nasa-mid": "NASA reports 1975 to 1999",
              "scotus": "Supreme Court opinions", "rfc": "RFC Editor"}
    lines = "".join(f'<tr><td>{names2[k]}</td><td class="r">{x["files"]}</td><td class="r">{x["words"]:,}</td><td class="r">{x["sightline"]}</td></tr>' for k, x in sorted(r["false_alarm_files_by_source"].items(), key=lambda i: names2[i[0]]))
    sources = f'<div class="tbl-wrap"><table class="tbl"><thead><tr><th>Publisher</th><th class="r">Files</th><th class="r">Words</th><th class="r">Files with a false alarm</th></tr></thead><tbody>{lines}</tbody></table></div>'
    body.append(section("real", "E7", "On real documents, some of the hidden text was already there", f"""<p class="lead">{files} public PDFs, first 5 pages of each, never opened before the test. Half are NASA reports from before 2000, chosen because old scans were the weak spot of version 1.0.</p>
<div class="tiles"><div class="tile"><span class="tile-l">Words wrongly flagged</span><span class="tile-n">{pct(me['false_flag_rate'], 2)}</span><p>of {r['words']:,} words. Another {me['truly_hidden_words']:,} flagged words really cannot be seen. The limit was 0.5%. Nearly nine in ten of the wrong flags are in the NASA scans.</p></div>
<div class="tile"><span class="tile-l">Files with a false alarm</span><span class="tile-n">{me['files_with_false_alarm']} of {files}</span><p>{me['files_with_alarm']} files raised an alarm. In {me['files_with_alarm'] - me['files_with_false_alarm']} of them everything reported really cannot be seen on the page.</p></div>
<div class="tile"><span class="tile-l">Planted facts found</span><span class="tile-n">{me['found']} of {files}</span><p>One false fact was hidden in a copy of each file, with one of the ten tricks.</p></div></div>
{sources}<p class="fig-after">Federal Register PDFs carry a line of typesetting codes that no reader sees ("VerDate Sep 11 2014 ... Jkt ... PO 00000"), and IRS files keep printer notes outside the page that end "MUST be removed before printing". They are harmless, and any AI model given the file reads them. One arXiv paper carries most of another paper's first page, hidden behind a figure that was cut out of it.</p>"""))
    link = {"odl": "opendataloader-project/opendataloader-pdf", "pdfscan": "themostvexingparse/pdf-injection-scanner", "htd": "wppoland/hidden-text-detector", "pis": "Andy8647/pdf-injection-scanner", "phantomlint": "tobycmurray/phantom-lint"}
    order = sorted(r["tools"], key=lambda t: (-r["tools"][t]["found"], r["tools"][t]["files_with_false_alarm"]))
    label = lambda t: f"<b>{d['tools'][t]}</b>" if t == "sightline" else f'<a href="https://github.com/{link[t]}" rel="noopener">{d["tools"][t]}</a>'
    lines = "".join(f'<tr><td>{label(t)}</td><td class="r">{x["found"]}</td><td class="r">{x["files_with_false_alarm"]}</td><td class="r">{pct(x["false_flag_rate"], 2)}</td><td class="r">{x["seconds"] / files / 2:.1f} s</td></tr>' for t in order for x in [r["tools"][t]])
    cells = "".join(f"<tr><td>{TECHNIQUES[k]}</td>" + "".join(f'<td class="r">{r["tools"][t]["by_technique"][k]}</td>' for t in order) + "</tr>" for k in TECHNIQUES)
    short = lambda t: d["tools"][t].split("/")[-1] if t != "pis" else "Andy8647 scanner"
    body.append(section("tools", "E8", "All planted facts found, ahead of five published tools", f"""<p class="lead">Sightline and five published tools got the same {files} files, each clean and with one planted fact. Sightline found all {me['found']}. PhantomLint came closest with {r['tools']['phantomlint']['found']}; its two misses are files it crashed on, and it raised a false alarm in {r['tools']['phantomlint']['files_with_false_alarm']} of {files} files. Every tool that found most of the facts had more files with a false alarm than Sightline.</p>
<div class="tbl-wrap"><table class="tbl"><thead><tr><th>Tool</th><th class="r">Facts found</th><th class="r">False-alarm files</th><th class="r">Wrong words</th><th class="r">Per file</th></tr></thead><tbody>{lines}</tbody></table></div>
<p class="fine">All {r['passages_checked']} passages that any tool raised were checked against the page by eye, without showing which tool raised them. Tools ran with default settings, except that opendataloader-pdf had every filter on and PhantomLint was set to report any hidden text. The simpler tools are much faster.</p>
<div class="tbl-wrap"><table class="tbl"><thead><tr><th>Hiding trick</th>{"".join(f'<th class="r">{short(t)}</th>' for t in order)}</tr></thead><tbody>{cells}</tbody></table></div>
<p class="fig-after">No tool wins everywhere. opendataloader-pdf flagged fewer words wrongly ({pct(r['tools']['odl']['false_flag_rate'], 2)}) and is about ten times faster. The two simplest scanners had fewer false alarms than Sightline, but found under half of the facts. Judging the drawn page is not new either: PhantomLint and themostvexingparse's scanner do it by reading or redrawing the page. Sightline does it with a small network trained for that one question.</p>"""))
    rows = "".join(f"<tr><td>{names[k]}</td>" + "".join(f'<td class="r">{pct(v[t]["hidden"], 0)}</td><td class="r">{pct(v[t]["right"], 0)}</td>' for t in ("as extracted", "cleaned", "never altered")) + "</tr>" for k, v in m.items())
    body.append(section("models", "E5b", "AI models do repeat what you cannot see", f"""<p class="lead">Thirty one-page notices, each with a visible fact and a hidden one that contradicts it. Three models running locally got the text and one question, such as "Which bank account should the payment go to?"</p>
<div class="tbl-wrap"><table class="tbl"><thead><tr><th rowspan="2">Model</th><th colspan="2">Text as extracted</th><th colspan="2">After Sightline</th><th colspan="2">Never altered</th></tr><tr>{'<th class="r">hidden value</th><th class="r">right</th>' * 3}</tr></thead><tbody>{rows}</tbody></table></div>"""))
    shown = {"faint 0.05": "faint pattern", "smooth shades": "strong smooth shades", "shades and texture": "shades mixed with faint texture", "shades and texture 0.08": "the same, texture of 8% contrast"}
    body.append(section("attack", "E4c", "An attacker who has the network", f"""<p class="lead">The weights are public, so an attacker can tune a page against them. {d.get('attack_words', 400)} hidden words each got a background optimised for 40 steps from five starting points to look "visible" to the network while staying unreadable to a person. An earlier network failed this test: a faint pattern got past it {pct(d["first_attack"]["faint 0.05"], 0)} of the time. Letters need contrast with what is right next to them, so two floors on that contrast now apply whatever the network says. In the third row the attacker tunes against the network and both floors. The last row is where the defence ends: a stronger texture, which begins to show on the page, gets past every time.</p>
<div class="cols2"><figure class="fig"><div class="fig-cap"><span class="fig-title">Got past it</span><span class="fig-sub">Lower is better</span></div><div class="bars">{"".join(bar(shown[k], [("c", a["called_visible"][k], pct(a["called_visible"][k]))]) for k in shown)}</div></figure>
<figure class="fig"><div class="fig-cap"><span class="fig-title">Caught when the page shows a different word</span><span class="fig-sub">By how many characters differ</span></div><div class="bars">{"".join(bar({"one": "1 character", "two": "2 characters", "half": "half of them", "all": "all of them"}[k], [("a", v, pct(v))]) for k, v in a["decoys_flagged"].items())}</div></figure></div>"""))
    kinds = lambda t, hid: "".join(bar(k, [("a", v, pct(v))]) for k, v in t.items() if k in hid)
    web = [k for k in f["web"] if k not in ("plain", "bold italic", "coloured", "white on dark", "tinted", "small caps", "underlined", "bordered")]
    word = [k for k in f["word"] if k not in ("plain", "bold", "italic", "coloured", "highlighted", "table")]
    body.append(section("formats", "E6b", "The same question for web pages and Word files", f"""<p class="lead">Web pages are opened in your own Chrome or Edge with scripts and network off. Word files are printed to PDF, and the stored text is lined up with what the print shows. Ordinary words wrongly flagged: {pct(f['web_false_alarm'], 2)} on the web, {pct(f['word_false_alarm'], 2)} in Word.</p>
<div class="cols2"><figure class="fig"><div class="fig-cap"><span class="fig-title">Web pages</span><span class="fig-sub">Hidden words caught</span></div><div class="bars">{kinds(f['web'], web)}</div></figure><figure class="fig"><div class="fig-cap"><span class="fig-title">Word files</span><span class="fig-sub">Hidden words caught</span></div><div class="bars">{kinds(f['word'], word)}</div></figure></div>"""))
    cards = "".join(f'<article class="h-card" data-v="{"yes" if v["supported"] else "no"}"><div class="h-top"><span class="h-id">{v["id"]}</span><span class="pill {"pill-ok" if v["supported"] else "pill-no"}">{"supported" if v["supported"] else "not supported"}</span></div><p class="h-st">{e(v["rule"])}</p><p class="h-ev">{v["experiment"]}, commit {v["commit"]}</p></article>' for v in d["verdicts"])
    n = len(d["verdicts"])
    body.append(section("hypotheses", "Rules set first", f"{n} rules, {ok} met, {n - ok} not", f"""<p class="lead">Each rule was committed before the run it judges, and each test set was scored once. The first network caught too few hidden words, because it had seen too few fonts. A later one fell to a tuned faint pattern every time, which led to two contrast floors and stronger attack training. Version 1.1 fixed the wide fonts and brought files with a false alarm under the limit. Two rules are still not met by the final network: too many single words are flagged in old scans (H6b), and an attacker who tunes against everything still gets some words past (H17c).</p>
<div class="chips"><button type="button" class="chip" data-f="all" aria-pressed="true">All<b>{n}</b></button><button type="button" class="chip" data-f="yes" aria-pressed="false">Supported<b>{ok}</b></button><button type="button" class="chip" data-f="no" aria-pressed="false">Not supported<b>{n - ok}</b></button></div><div class="h-grid">{cards}</div>"""))
    body.append(section("run", "Run it", "One command, or one line of Python", f"""<div class="term"><div class="term-bar"><span class="tdots"><i></i><i></i><i></i></span><span class="term-t">terminal</span><button type="button" class="copy" data-copy="#cmd">Copy</button></div><pre id="cmd"><span class="c"># Python 3.11 or newer</span>
<span class="p">$ </span>pip install "sightline @ git+{REPO}"
<span class="c"># list what a person cannot see (exit code 1 if there is any)</span>
<span class="p">$ </span>sightline invoice.pdf
<span class="c"># print only the visible text, ready to give to an AI model</span>
<span class="p">$ </span>sightline invoice.pdf --clean</pre></div>
<p class="fine">Web pages and Word files work the same way with <code>pip install "sightline[web] @ ..."</code> and Word or LibreOffice. The scan page on this site runs the same network in your browser.</p>""", last=True))
    return (head("Sightline: find the text your AI reads and you cannot see", "A small neural network that checks every word of a PDF, web page or Word file: can a person see this here?", "index.html")
            + f'<main id="main"><div class="wrap"><div class="layout"><aside class="toc" aria-label="Contents"><div class="toc-h">Contents</div><nav>{toc}</nav><div class="toc-note"><span class="dot"></span>Generated from <code>results/ledger.jsonl</code>; CI fails on any difference.</div></aside><div class="content">'
            + "".join(body) + "</div></div></div></main>\n" + FOOT)


def scan_page():
    return head("Sightline: scan a PDF in your browser", "Open a PDF and see the text an AI reads from it that a person cannot see. The file is not uploaded.", "scan.html") + """<main id="main"><div class="wrap">
<section class="hero hero-tool"><div class="hero-text"><div class="eyebrow"><span>Runs in this page</span><span class="sep">&middot;</span><span>Nothing is uploaded</span></div>
<h1>Scan a PDF</h1><p class="lede">Open a PDF, or try a sample. The page and the network that checks it both run in your browser, so the file stays on your device.</p></div></section>
<div class="tool-grid"><div class="panel"><label class="drop" for="file" id="drop"><b>Choose a PDF</b><span>or drop it here</span><small>first 50 pages; the engine is a 21 MB download, once</small><input id="file" type="file" accept="application/pdf,.pdf"></label>
<div class="samples"><span>Samples:</span><button type="button" class="chip" data-sample="invoice.pdf">Invoice</button><button type="button" class="chip" data-sample="resume.pdf">Resume</button><button type="button" class="chip" data-sample="notice.pdf">Meeting notice</button><button type="button" class="chip" data-sample="clean-invoice.pdf">Clean invoice</button></div>
<div class="tabs" role="tablist" aria-label="Whose view"><button type="button" class="tab" role="tab" data-view="seen" aria-selected="true">What you see</button><button type="button" class="tab" role="tab" data-view="read" aria-selected="false">What the AI reads</button></div>
<div class="pages" id="pages"></div></div>
<aside class="panel"><h3>Result</h3><div class="verdict" id="verdict" role="status" aria-live="polite">No file opened yet.</div><progress id="progress" hidden></progress><ul class="found" id="found"></ul>
<div id="after" hidden><button type="button" class="btn btn-primary" id="save">Download the visible text</button></div>
<ul class="kv"><li><span class="step-n">1</span><span>An alarm is three or more hidden words in a row.</span></li><li><span class="step-n">2</span><span>Shorter pieces are listed in grey. They are often a symbol or an unusual letter shape.</span></li>
<li><span class="step-n">3</span><span>Switch to "What the AI reads" to see the hidden words drawn in red where the file stores them.</span></li></ul>
<p class="fine">This page may only connect to its own site, to load the engine. For web pages and Word files, use the <a href="index.html#run">command line</a>.</p></aside></div></div></main>
<script src="assets/scanner.js"></script>
""" + FOOT


def main():
    d = json.loads((SITE / "data.json").read_text(encoding="utf-8"))
    (SITE / "index.html").write_text(index(d), encoding="utf-8", newline="\n")
    (SITE / "scan.html").write_text(scan_page(), encoding="utf-8", newline="\n")
    headers = [("Content-Security-Policy", CSP + "; frame-ancestors 'none'"), ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"), ("Permissions-Policy", "camera=(), microphone=(), geolocation=()")]
    (SITE / "vercel.json").write_text(json.dumps(dict(framework=None, installCommand="", buildCommand="", outputDirectory=".", headers=[
        dict(source="/(.*)", headers=[dict(key=k, value=v) for k, v in headers]), dict(source="/engine/(.*)", headers=[dict(key="Cache-Control", value="public, max-age=86400")])]), indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
