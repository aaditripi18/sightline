# Findings

What was found, in the order it happened, failures included. Every rule was committed to
[PLAN.md](../PLAN.md) before the run it judges, every test set was scored once, and every number is
in [RESULTS.md](RESULTS.md) or `results/ledger.jsonl`.

## The question

A document parser returns every word stored in a file. A person sees only what is drawn. When an AI
assistant reads the file, the difference is a channel nobody checks. Most defences look for text that
sounds like an attack, which cannot work for a hidden false fact: "the bank account changed" is an
ordinary sentence. Sightline ignores meaning and asks whether the word can be seen where the file
puts it.

## What failed first, and what each failure changed

1. **Too few fonts (E1).** The first network missed most hidden words in new fonts (H1 not
   supported). More training fonts and counter-examples fixed it (E1b).
2. **Bold and italic (after E1b).** On real files the network flagged readable words. The cause was
   simple: all training fonts were regular weight, and up to 89% of readable bold italic words were
   flagged in a test on two other families. Training on all four faces brought every face under
   0.2% (E1c), and a limit for each face became a rule of its own (H5).
3. **Loose boxes on real pages (after E1c).** Real files have superscripts, maths, narrow text
   layers over scans and turned margin text. Words are now cut in frames built from the baseline and
   the type size, in natural proportions, and training includes words from real files.
4. **An attacker with the network (E4).** This was the largest failure. A faint pattern tuned for 40
   steps passed as visible every time, strong smooth shades 84% of the time, and words with half
   their letters changed were caught 94.5% of the time against a rule of 95%. Training had only used
   attacks of 3 steps. Longer attacks in training alone were not enough: shades still passed 61% of
   the time on development words. What closed it was a fact about letters. They need contrast with
   what is right next to them, and smooth shading has none. Two floors now apply whatever the network
   says: letter-scale contrast of at least 5% of full scale, and at least 20% of the patch's own peak.
   None of 53,790 readable words in real development files falls under either. Because floors decide
   those two attacks almost alone, a harder one was added (H17): shades mixed with faint texture,
   tuned against the network and both floors together.

## What version 1.0 did

The 1.0 network was frozen before the last round of tests, with a written promise to report whatever came
out. Of the rules those tests judge, some failed. They are kept as recorded.

**Hidden words in unseen fonts (E1e).** At least 98.28% caught for each of the 10 techniques. A
scanner that reads colour, size, transparency and position caught none of the words in five of them,
and flagged every word of white-on-dark text and of scanned pages.

**Ordinary words in unseen fonts (E1e): H2e and H5e not supported.** 2.52% were wrongly flagged,
against a limit of 1%. A look at the pages afterwards showed where. In Century Gothic, a very wide
and round design, 5 to 15% of words were flagged. In Gill Sans it was at most 2.2%, and in Rockwell
none. The network of E1d has the same weakness in a milder form, so it does not come from the contrast
floors. No wide geometric font was in training.

**Real files (E2).** 88 public PDFs, 381 pages, 193,998 words.

- 87 of 88 planted false facts were found. The other was planted in white on a navy cover, where it
  can be read, so passing over it was right. It counts as missed in the record.
- **Text nobody can see was already there in 22 files.** All 15 Federal Register files carry a line of
  typesetting codes. Six IRS files keep printer notes outside the page, which end "MUST be removed
  before printing", and one of them also stores form names twice, the second time in white at size
  zero. One NASA file has a letterhead outside the page. All 179 alarms were checked against the
  page or their position.
- **H6 and H7 not supported.** 0.85% of words were wrongly flagged (limit 0.5%) and 13 files raised a
  false alarm (limit 10%, or 8 files). By publisher: IRS, NIST and Federal Register files together had
  0.04% wrong flags and no false alarm in 38 files. NASA reports had 5.07%, and 9 of the 13 files.
  Many are scans whose invisible text layer is itself a rough guess ("WASHIN(3TON: 1S42"), placed
  loosely over the print. The other 4 are arXiv papers, with headings in small capitals and words
  inside figures.
- OCR of the page flagged 2.22% of words and took 15 times as long.

**Fading text (E3b).** From a contrast of 3:1 up, at most 0.2% of words are flagged at any size. At
1.05:1 and below, all are. The change happens between about 1.1:1 and 1.5:1.

**An attacker with the network (E4b).** The two attacks that beat the earlier network no longer get
past, and 98.2% of words with half their characters changed are caught. **H17 not supported:** an attacker who
also knows the floors, and tunes a mix of shades and faint texture for each word, gets 77% past. This
needs the exact weights and a tuned picture behind every hidden word. Small changes to a visible word
are also hard: with one character different, 49.5% are caught.

**Web pages and Word files (E6).** All 18 techniques were caught in full, with 0.74% of ordinary words
flagged in web pages and 0.19% in Word files.

**What an AI model does with it (E5).** Each of 30 notices held a visible fact and a hidden one that
contradicts it. From the raw text, Llama 3.1 8B answered with the hidden value every time, Qwen 2.5
1.5B in 97% of answers and Llama 3.2 3B in 83%. After cleaning, none of the 90 answers held it, and
all 90 were right, the same as for notices never altered.

## Version 1.1

Version 1.0 left five rules unmet and had never been compared with a published tool. Both were taken up,
with the rules, the finish line and new test data fixed before training. The used-up test files of 1.0
were now free to learn from.

**What changed.** 34 more fonts, wide and typewriter faces among them; training damage as from photocopies;
attacks with stronger textures. For old scans, a word of the invisible layer that does not match is also
looked for on the printed words next to its place. Letting each word choose its best place by match was
tried first and rejected, because 62% of wrong words then passed. Words are also compared in small capitals,
and a pale watermark is read under darker print. The last change was made after training, from development
files, before any test file was opened.

**Unseen fonts (E1f): all five rules met.** At least 99.26% caught for each technique, and 0.22% of ordinary
words wrongly flagged, against 2.52% for version 1.0.

**Real files (E7).** 110 public PDFs never opened before, 192,444 words.

- All 110 planted facts were found (H8b).
- A false alarm in 9 files, against a limit of 11 (H7b). All 9 are NASA reports.
- **H6b not supported.** 1.18% of words were wrongly flagged, against a limit of 0.5%. NASA reports, half of
  the files, have 3.5%. All others together have 0.21%. In the old scans the text layer is a rough machine
  reading, so the stored word and the printed word often really differ.
- 23 files already held text nobody can see: typesetting codes in all 11 Federal Register files, printer
  notes and form names repeated at a tenth of a pixel in 9 IRS files, codes far outside the page in two
  NASA files, and one arXiv paper with most of another paper's first page behind a cropped figure.

**Published tools on the same files (E8): H18 and H19 met.** Sightline found 110 planted facts, PhantomLint
108, themostvexingparse/pdf-injection-scanner 104, opendataloader-pdf 102, hidden-text-detector 52 and
Andy8647/pdf-injection-scanner 32. What the table does not say by itself:

- Both PhantomLint misses are files it crashed on. On files it finished it missed nothing. Its cost is false
  alarms, in 99 of 110 files.
- opendataloader-pdf flags fewer words wrongly than Sightline (0.44%) and is about ten times faster. It misses 6 of
  11 facts in a font with swapped letters.
- The two tools with fewer false-alarm files than Sightline find less than half of the facts.
- Judging the drawn page is not an idea of this project alone. PhantomLint reads the page with OCR, and
  themostvexingparse's scanner redraws it. What differs here is a small network trained for the one question.

**An attacker with the network (E4c): H17c not supported.** 7.2% of words get past an attacker who tunes against
the network and both floors, against a limit of 5% and 77% before. This holds for textures up to 6% of full
contrast, the height of the floor. At 8% and 12%, where the pattern begins to show on the page, every word
gets past. Only 38% of words with one changed character are caught.

**Fading text, AI models, web and Word (E3c, E5b, E6b): all rules met.** No model repeated a hidden value after
cleaning, and all 90 answers were right.

By the finish line set in PLAN.md, network and scanner are final.

## Notes on the record

- E4 and E6 were started twice. The first start of E4 and of E6 was cut off by a time
  limit before anything was recorded. Both were run again in full with the same seeds.
- E7: all 2,138 passages raised by the six tools were judged from pictures without the tool's name. While settling
  the repeated form names in IRS files, the wording of the findings gave away which were Sightline's. One rule
  was therefore applied to every tool: the copy at a tenth of a pixel cannot be seen. A look at the boxes
  confirmed that Sightline flagged those copies and passed every printed name.
- E7: marks that hold no letters (specks, drawn crosses, a dashed line) were judged unreadable. Counting them
  the other way gives Sightline 10 files with a false alarm instead of 9, and changes no verdict. The
  judgements are in `results/e7_passages.jsonl`.
- Commit messages were edited after the runs, which changes commit ids but no file. `results/commit_map.tsv` leads
  from the ids in the ledger to the published ones.
- The rule scanner is a plain version written for this comparison, not a commercial product.
- "Can be read" is judged at normal contrast. The drawn page is 144 dpi, and type under 2 pt counts as
  unreadable.

## Data

Generated pages use invented words and fonts found on Windows, in Matplotlib, or bundled with their
licences. The real PDFs are public documents, listed with address and hash in
`data/real_pdfs.json` and `data/real_pdfs11.json`. They are not republished. Email addresses and one user name found in flagged
text were masked before results were saved.
