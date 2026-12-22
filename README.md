# Sightline

**Live site and in-browser scanner: SITE_URL**

A personal AI/ML project. AI assistants read invoices, resumes and web pages for us, and a file can
hold text that never shows on the page: white on white, under an image, off the edge. The assistant
reads it and believes it. Sightline checks every stored word against the picture a person gets, and
asks one question: **can a person see this word here?**

It ignores what the text says. A hidden *fact* ("the bank account changed to ...") contains no
instruction for a prompt-injection filter to catch, but it is just as invisible as a hidden command.

## Results

<!-- results -->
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
PDFs are public documents listed with source and hash in `data/real_pdfs.json`; `experiments/fetch.py`
downloads them, and they are not republished here. The recorded experiments use fonts that ship with
Windows; elsewhere the tests draw those pages in a bundled font.

| Path | What |
|---|---|
| `sightline/` | PDF, web and Word readers, the network and its weights, the scanner, the command line |
| `experiments/` | page generator, training, E1 to E6, the ledger |
| `scripts/` | report, site build, browser engine, sample files |
| `results/ledger.jsonl` | every recorded run, failures included |
| `site/` | the static site and the browser scanner, tested to agree with the Python one |

## Licence

MIT. See [LICENSE](LICENSE). Bundled fonts keep their own licences (`sightline/fonts/licences/`,
`site/assets/fonts/`).
