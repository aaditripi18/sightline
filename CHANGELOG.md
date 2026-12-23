# Changelog

## 1.1.0 (2026-12-23)

- New network, trained on 34 more fonts, on damage as from photocopies and scans, and against stronger attacks.
- Old scans: a word of the invisible text layer is also looked for on the printed words next to its place.
- Small capitals, and pale watermarks under darker print, are read.
- Compared with five published tools on 110 real PDFs Sightline had never seen (E7, E8).
- Every experiment run again on new data; 1.0 results stay in the ledger. The project is complete with this version.

## 1.0.0 (2026-12-23)

- Scanner for PDFs, web pages and Word files, as a command line, a Python function and a page that runs
  in the browser.
- Experiments E1 to E6 recorded in `results/ledger.jsonl`, with every rule and verdict in
  docs/RESULTS.md and the story in docs/FINDINGS.md.
