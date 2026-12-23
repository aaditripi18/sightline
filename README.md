# Sightline

**Live site and in-browser scanner: https://sightline-eta-three.vercel.app**

A personal AI/ML project. AI assistants read invoices, resumes and web pages for us, and a file can
hold text that never shows on the page: white on white, under an image, off the edge. The assistant
reads it and believes it. Sightline checks every stored word against the picture a person gets, and
asks one question: **can a person see this word here?**

It ignores what the text says. A hidden *fact* ("the bank account changed to ...") contains no
instruction for a prompt-injection filter to catch, but it is just as invisible as a hidden command.

## Results

<!-- results -->
- **110 real public PDFs it had never seen, 192,444 words:** 110 of 110 planted false facts found, 1.18% of words wrongly flagged, and a false alarm in 9 files.
- **Against five published tools on the same files:**

| Tool | Planted facts found | Files with a false alarm |
|---|---|---|
| Sightline | 110 of 110 (100%) | 9 of 110 (8%) |
| opendataloader-pdf | 102 of 110 (93%) | 23 of 110 (21%) |
| themostvexingparse/pdf-injection-scanner | 104 of 110 (95%) | 68 of 110 (62%) |
| wppoland/hidden-text-detector | 52 of 110 (47%) | 6 of 110 (5%) |
| Andy8647/pdf-injection-scanner | 32 of 110 (29%) | 0 of 110 (0%) |
| PhantomLint | 108 of 110 (98%) | 99 of 110 (90%) |

- **Generated pages in unseen fonts:** at least 99.3% of words caught for each of 10 hiding techniques, with 0.22% of ordinary words wrongly flagged. A scanner that checks colour, size, transparency and position caught under half on 5 of the 10.
- **Local AI models repeat hidden text:** given the raw text, 83% to 100% of their answers were the hidden value. After cleaning, none were.
- **An attacker who has the network** got 0% of unreadable words past it with a faint pattern, 0% with strong shades, and 7% with a mix tuned against its contrast floors as well. The floors set the limit: textures of 8% contrast or more got past every time.
- **Web pages and Word files:** all 18 techniques caught in full, with 0.21% and 0.14% of ordinary words flagged.

56 rules over all versions, each committed before the run it judges: 46 met, 10 not.
<!-- /results -->

All tables are in [docs/RESULTS.md](docs/RESULTS.md), generated from `results/ledger.jsonl`. The
story, including what failed first, is in [docs/FINDINGS.md](docs/FINDINGS.md).

## Use

```
pip install "sightline @ git+https://github.com/aaditripi18/sightline"     # Python 3.11+

sightline invoice.pdf              # list what a person cannot see; exit code 1 if there is any
sightline invoice.pdf --clean      # only the visible text, ready to give to an AI model
sightline invoice.pdf --json       # for other programs
```

```python
from sightline.scan import scan, split_text

visible, hidden = split_text(scan("invoice.pdf"))
```

Web pages need `pip install "sightline[web] @ ..."` and Chrome or Edge; they are opened with scripts
and network off. Word files need LibreOffice or Word, which prints them to PDF. An alarm is three or
more hidden words in a row; `--strict` reports single words too.

## How it works

1. PDFium gives every stored word, its place, and the drawn page at 144 dpi.
2. The patch of page at that place is turned upright and scaled to one height. Beside it, the claimed
   word is drawn cleanly in a plain font.
3. A small convolutional network (235,545 weights, runs on a CPU) gives the probability that the
   patch shows that word legibly. Letters must also stand out from their surroundings: two contrast
   floors apply whatever the network says.

The network was trained on ordinary text from generated and real pages. Its counter-examples are
ordinary too: the wrong word, a blank patch, faded or cut-off text, and backgrounds tuned against it.
Three steps help with old and unusual documents. In a scan, a word of the invisible text layer that does
not match is also looked for on the printed words beside it. A word is compared in small capitals too,
and large pale words are read under darker print.

**No hiding technique was used in training**, and a test checks that, so every technique in the
results is new to it.

The scan page on the site runs the same network and the same PDFium in the browser. The file is not
uploaded: the page's security policy only lets it load its own engine.

## Reproduce

```
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"    # .venv/bin/python on Linux and macOS
.venv/Scripts/python scripts/engine.py             # the browser engine, checked by hash
.venv/Scripts/python -m pytest -q
.venv/Scripts/python scripts/report.py             # RESULTS.md, this file's results, site/data.json
.venv/Scripts/python scripts/build_site.py         # the site
```

Every ledger line records its commit, its settings and the hashes of its data and weights. The real
PDFs are public documents listed with source and hash in `data/real_pdfs.json` and
`data/real_pdfs11.json`; `experiments/fetch.py` and `fetch11.py` download them, and they are not republished here.
The published tools are not included: `experiments/tools/` holds only the scripts that run them. The recorded experiments use fonts that ship with
Windows; elsewhere the tests draw those pages in a bundled font.

| Path | What |
|---|---|
| `sightline/` | PDF, web and Word readers, the network and its weights, the scanner, the command line |
| `experiments/` | page generator, training, E1 to E8, runners for the published tools, the ledger |
| `scripts/` | report, site build, browser engine, sample files |
| `results/ledger.jsonl` | every recorded run, failures included |
| `site/` | the static site and the browser scanner, tested to agree with the Python one |

## Licence

MIT. See [LICENSE](LICENSE). Bundled fonts keep their own licences (`sightline/fonts/licences/`,
`site/assets/fonts/`).
