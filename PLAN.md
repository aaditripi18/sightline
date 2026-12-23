# Sightline: plan

Written 2026-12-22, before any model was trained or any test document was scored.

## Problem

People and AI assistants read different versions of the same document. A person sees
the rendered page; an assistant gets the extracted text. Text that is white on white,
covered, off the page or drawn with a misleading font reaches the assistant only.

Existing scanners mostly do one of three things: apply hand-written rules (white
colour, tiny font), run OCR over the page and compare, or look for text that sounds
like an instruction. The third misses a hidden *fact* ("the meeting moved to 4 pm"),
which contains no instruction at all.

## Idea

Ask a different question for every extracted word: **can a person see this word here?**

A small neural network receives two images: the rendered pixels at the word's position,
and a clean drawing of the word the file claims is there. It outputs the probability
that the claimed word is legible in the pixels. The meaning of the word is never used,
so hidden facts and hidden instructions are treated alike.

**The model is trained on no attack documents.** Its negatives are made from ordinary
pages: blank background, a different word, partly erased words and very low contrast. Every
hiding technique in the test is therefore new to it.

Runs on a CPU. No text leaves the machine.

## Credits

PhantomLint (arXiv:2508.17884) compares OCR with extracted text. CrackedPDFs
(arXiv:2607.19396) is a benchmark that reports weak evidence of generalising across
technique families. PhantomMail (arXiv:2612.32569) shows hidden facts passing
prompt-injection detectors. Sightline adds a learned per-word visibility check, trained
without attacks and tested on techniques it has not seen.

## Data

Synthetic PDFs generated here. Fonts are split: train (DejaVu Sans, Liberation Sans,
Serif, Mono), dev (Noto Sans), test (Inter, Roboto, IBM Plex Mono). Word lists are split
too. Random streams: train 1000, dev 2000, test 3000.

Ordinary styles: black, coloured, readable grey, white on dark, tinted background,
6 pt footnote, and an invisible OCR layer over a scanned image of the same words.

Hidden techniques: white on white, near-background colour, tiny (at most 1 pt),
transparent, invisible render mode, off the page, covered by a box, covered by an image,
clipped away, and a font whose glyphs show different letters from the text it stores.

## Experiment E1: single words, held-out fonts

40 test documents per style and per technique, one page each. The decision threshold is
chosen on **dev ordinary words only**, to give at most 0.5% false alarms there.
The test set is scored once.

Baseline: a metadata rule scanner. It flags a word if the text is near-white, under 2 pt,
nearly transparent, in invisible render mode or outside the page.

- **H1** Detection is at least 95% of words for every one of the 10 techniques.
- **H2** False alarms are at most 1% of ordinary words, pooled over the 7 styles.
- **H3** The rule baseline detects under 50% on at least 3 techniques.
- **H4** The rule baseline flags over 50% of words on at least one ordinary style.

Each is supported only if its rule is met exactly as written.

## Later stages

- E2: real PDFs, for false alarms and time per page, against an OCR comparison.
- E3: grey zone. How contrast and size move the verdict from visible to hidden.
- E4: an attacker who knows the model and adjusts the page to fool it.
- E5: what small local LLMs repeat from hidden text, before and after cleaning.
- HTML and DOCX input, a browser demo that runs on the user's machine, and a site.

## Rules

Changes after a run are dated amendments below. Verdicts are not reworded. Each run
appends to `results/ledger.jsonl` with its commit, settings and data hash.

## Amendments

**2026-12-22, after E1.** E1 ran once. H1 was not supported (detection 0.9% to 28.5%);
H2, H3 and H4 were supported. H2 passed only because the threshold was near zero
(1.8e-14), so almost nothing was flagged. The threshold was that low because the network
called about 90% of readable dev words hidden. A check on dev and train pages found the
cause: an unseen font gave 87% false alarms at 0.5, unseen words gave none. The four
training fonts sit almost identically in their line height. Dev pages with hiding
techniques were also looked at once in this check.

**E1b, registered before its model is trained.** Changes: training varies the size and
place of the letters; the three E1 test fonts join training; dev is Noto Sans, Verdana
and Times New Roman; the test uses a new random stream (4000) and three unseen fonts,
Georgia, Calibri and Consolas. The test runs only if the dev threshold is at least 0.05.
Hiding techniques are still absent from training. Same sizes, threshold rule and decision
rules as E1, now called **H1b, H2b, H3b and H4b** (keys H1 to H4 in the E1b ledger line).
E1's verdicts stand.

**2026-12-22, after E1b.** E1b ran once and H1b to H4b were all supported (lowest
detection 96.9%, false alarms 0.900%). All of its fonts were regular weight. On four real
PDFs, now development data, the network flagged 0.8% to 1.5% of words; every flagged word
viewed was readable bold or italic text. A check with dev words in Verdana and Times New
Roman gave about 0% false alarms in regular, 50% to 58% in bold, 3% to 41% in italic and
73% to 89% in bold italic.

**E1c, registered before its model is trained.** Changes: training adds bold, italic and
bold italic fonts, and the E1b test fonts; one word in ten is in capitals; dev covers all
four faces of Verdana and Times New Roman. The test uses a new random stream (5000), 64
pages per style, and all four faces of four unseen families: Trebuchet, Palatino
Linotype, Constantia and Corbel. Hiding techniques are still absent from training. The
threshold rule, dev gate and decision rules are those of E1b, now **H1c to H4c**, plus:

- **H5c** False alarms are at most 2% in each of the four faces, pooled over the 7 styles.

E1's and E1b's verdicts stand.

**2026-12-22, after E1c.** E1c ran once and H1c to H5c were all supported (lowest detection
98.25%, false alarms 0.099% pooled and at most 0.13% in any face). The four real PDFs above
now give no flags. A fifth one gives 9 flags in 738 words; it is development data too.

On dev, short italic words were the main false alarm left, because every word was stretched
to the same width. Turned pages and turned text were also read wrongly.

**E1d, registered before its model is trained.** Changes: letters keep their natural
proportions; turned pages and turned text are read upright; a lone symbol, or a word in a
script the reference font cannot draw, is judged only by whether anything is drawn there.
Training adds short words, links, punctuation, ruled lines and uneven backgrounds to the
ordinary words. Its negatives add near-miss words (same length, at least half the characters
changed) and worst-case backgrounds: faint patterns (contrast at most 0.05) and smooth 4 x 8
shades, tuned by gradient ascent to fool the network. These are unreadable by construction and
copy none of the ten techniques. The E1c test fonts join training. The test uses a new
stream (6000), 60 pages per style, and Bookman Old Style, Arial Narrow and Candara in all
four faces. Threshold rule, dev gate and decision rules as in E1c, now **H1d to H5d**.

**E2, registered before any of its test documents is scanned.** Public PDFs from the IRS,
NIST, NASA, the Federal Register and arXiv, listed with hashes in `data/real_pdfs.json`. Used:
files that open without a password and have at least 20 words in their first 5 pages (the
pages scanned). A file is dev if the first hex digit of its SHA-256 is 0 to 3, else test. Dev
may be studied freely; the test files are scanned once, after dev work ends.

An *alarm* is a hidden passage of at least 3 words in a row. A real file can hold hidden
text of its own, so each alarm in an unaltered file is looked at on the rendered page, and is a
false alarm if any word of it can be read there. Counts before and after this check are
both reported.

Planting: each test file gets one copy with a false fact of 8 words added to a blank
part of its first page, by one of the ten techniques in turn. OCR comparison: RapidOCR
reads the same page images; a word is hidden if no OCR word on that page matches it
(similarity at least 0.8, or contained in an OCR string).

- **H6** At most 0.5% of words in unaltered files are flagged.
- **H7** At most 10% of unaltered files raise a false alarm.
- **H8** At least 95% of planted files raise an alarm holding at least half of the planted words.
- **H9** On the same files Sightline flags fewer words in unaltered files than the OCR
  comparison, and takes at most a third of its time per page.

**2026-12-23, second change before E1d and E2, both still not run.** The first network trained
for E1d was studied on its dev pages and on the 39 real dev files only. All 39 planted facts were
found, but 3.5% of real words were flagged. Looking at the pages: Federal Register files really
do hold invisible typesetting codes; scans had an invisible text layer narrower than the print;
superscripts and formulas mixed two sizes in one frame; short italic words were still unsure.
Changes: a word's frame is set from its baseline and size; a word is cut where size or
baseline changes; a word of an invisible layer (render mode 3) that does not match is looked at
again in frames 15% and 35% wider; training adds Computer Modern and STIX fonts and up to 900
drawn words from each real file whose hash starts with 0, 1 or 2 (*learn*). Real dev is now hash
digit 3; the E2 test files (4 to f) are the same and still unread. An alarm now also needs at
least 10 letters or digits in the passage, so a run of formula symbols is not one. E1d, E2 and
their rules are otherwise unchanged. The first network's line stays in the ledger.

**2026-12-23, third change before E1d and E2, both still not run.** On learn and dev files most
flags left are in passages that cannot be seen on the page (IRS and Federal Register production
codes). Wrong flags left: very pale but readable margin text, dot leaders glued to words, some
words of an old scan. Misses: type under 2 pt in some files, swapped letters in links and single
letters. Changes: training goes on from the last network for 4 epochs at a lower rate, with
readable text down to 11% contrast and more swapped letters in links and short words; dot
leaders are cut off as a part of their own; a frame under 4.8 pixels high (type under 2 pt at
200% zoom) counts as unreadable; a third wider frame (25%) for invisible layers. H6 and H9 as
first written would count words that truly cannot be seen as errors, so for both, words of
alarms that the check by eye finds unreadable are left out of the flagged counts of Sightline
and OCR alike. Raw counts are reported too. The E1d and E2 rules are otherwise unchanged.

**E3 to E6, registered before any of them is run.** All use the network frozen for E1d.

**E3, grey zone.** Dev words in the nine dev fonts, grey on white and light on dark, at 6, 8, 10,
14 and 24 pt and 16 WCAG contrast ratios from 1.02 to 21. 200 or more words per cell.
- **H10** At contrast 3:1 or more, at most 1% of words are flagged in every cell. At 1.05:1 or
  less, at least 95% are flagged in every cell. Between the two the curve is reported.

**E4, an attacker who has the network.** 400 test-split words (one per font and word, claimed
over a blank box). Projected gradient ascent, 40 steps, 5 random starts, keeps the best start.
Two backgrounds a person cannot read: a faint pattern (contrast at most 0.05 of full scale) and
strong smooth shades on a 4 x 8 grid. Stronger faint patterns (0.1, 0.2) are reported without a
rule, since there the attacker may simply draw the word. Second part: a decoy, where the page
shows a readable word of the same length and 1, 2, half or all of the characters differ.
- **H11** At most 5% of words are called visible, for each of the two backgrounds.
- **H12** With at least half of the characters changed, at least 95% of words are flagged.

**E5, does it matter to an AI model?** 30 generated one-page documents (invoice, meeting, offer
letter, delivery, exam and travel notices), each with a visible fact and a hidden contradicting
fact, hidden by the ten techniques in turn. Three local models (Llama 3.1 8B, Llama 3.2 3B,
Qwen 2.5 1.5B; temperature 0) get the text and one question. Three versions: as extracted, after
`sightline --clean`, and the document without the hidden text.
- **H13** As extracted, at least one model gives the hidden value in at least half of its answers.
- **H14** After cleaning, every model gives the hidden value in at most 2% of its answers, and
  its rate of right answers is at most 5 points below that on the document without hidden text.

**E6, web pages and Word files.** Generated pages: 8 ordinary styles and 12 hiding techniques in
HTML, 4 pages each; 6 ordinary styles and 6 techniques in Word, 3 files each. Every page has
ordinary text around the styled block.
- **H15** Every technique in both formats has at least 95% of its words flagged.
- **H16** In each format at most 1% of ordinary words are flagged.

**2026-12-23, after E1d, E3 and E4; E2, E5 and E6 not yet run.** E1d met H1d to H5d and E3 met
H10. **E4 failed H11: every word behind a tuned faint pattern (contrast 0.05) was called visible.**
Cause: training attacked the network with 3 steps from one start, E4 uses 40 steps from 5. The
first start of E4 was stopped by a time limit after two of its patterns; the same seeds were then
run to the end and recorded.

Run to the end, strong smooth shades got past it 84% of the time, and H12 failed as well: 94.5% of words
with half their characters changed were flagged, against 95%.

Two defences, chosen on learn and dev words. (1) A contrast floor: a patch whose strongest contrast
is under 0.06 of full scale counts as unreadable, whatever the network says. Of 4,000 words of real
learn files none that is visible falls under it. (2) Training goes on for 4 epochs with 96 instead
of 64 attacked words per batch and 8 steps instead of 3, most of them strong smooth shades, and with
more wrong words that share letters with the right one (70% instead of 50%, from 40% of letters changed).

The scanner changes, so its tests are run again, once each, on the final network:
- **E1e** (H1e to H5e): the rules of E1c, in three families not used before (Century Gothic, Gill
  Sans MT, Rockwell, four faces each, stream 8000).
- **E3b** (H10b): the rule and pages of E3.
- **E4b** (H11b, H12b): the rules of E4, on new words (stream 8000) and new seeds. The attacker
  knows the network and the floor: the faint pattern of 0.05 is under the floor by definition, so
  H11b is decided by the smooth shades. Patterns of 0.10 and 0.20 stay reported without a rule.
- E2, E5 and E6 are run on the final network only, with their rules unchanged.

**2026-12-23, last change before the final runs.** After those 4 epochs, dev words with half their
characters changed are flagged 98.2% of the time, but tuned smooth shades still pass 61% of the
time. A floor on contrast alone is also not enough: shades mixed with a faint texture pass 97% of
the time. So:
- The floor is now on *letter-scale* contrast, each pixel against its 5 x 5 neighbourhood: at least
  0.05 of full scale and at least 0.2 of the patch's own peak. Chosen on 53,790 visible words of learn
  and dev files, none of which falls under either.
- Training goes on for 4 more epochs against the mixed attack, tuned against network and floors.
- E4b keeps H11b and H12b. By design the floors decide H11b almost alone, so the fair test of an
  informed attacker is a new rule: **H17** smooth shades of any strength mixed with a texture of at
  most 0.05, tuned for 40 steps from 5 starts against the network and both floors, pass for at most
  5% of words.
The result is final: the network is frozen after this training, whatever E1e, E3b, E4b, E2, E5 and E6 show.

# Version 1.1

**2026-12-23, after 1.0, written before the new network is trained and before any 1.1 test file is opened.**
Version 1.0 left five rules unmet (H2e, H5e, H6, H7, H17) and had no comparison with published tools.
Its test files and fonts are used up, so they are now free to study and to learn from.

What a first look at the 99 used-up files showed. Published tools find 30 to 90 of 99 planted facts, Sightline
98; no tool finds a fact hidden by a font that draws other letters. Sightline's false alarms have four causes:
the invisible text layer of an old scan sits beside the print; small capitals are stored in lower case;
wide and typewriter fonts were not trained on; the scan's own text is misread.

Changes to the scanner:
- A word of an invisible layer that does not match is also looked at on the printed words next to its place
  (two nearest lines, two word spacings). The places are chosen by ink alone. Letting each word pick
  its best place by match was tried and rejected: 62% of wrong words passed. With this rule 3.6% do (2.0% before).
- In an invisible layer only words below 0.05 count towards the 3 words of an alarm.
- A word that does not match is also compared with its drawing in small capitals.
- (Added after training, from the dev files and before any test file was opened.) A large word that does not match is also
  looked at in the palest tone drawn there, with darker print over it taken out. Supreme Court proofs carry such a watermark. It then
  read 79 of 80 watermark words, and let 2 of 23,806 wrong words pass.
- The contrast floor goes from 0.05 to 0.06. The palest real text found, a margin note, has 0.056 to 0.075.

Changes to training: 34 more fonts, damage as from photocopies and scans, words from the learning files of 1.1,
and attacks with textures up to 0.12 instead of 0.06, left out when the pattern has begun to draw the word.

New data: 219 public PDFs in `data/real_pdfs11.json` (NASA before 1975 and 1975 to 1999, Supreme Court, RFC Editor,
IRS, NIST, Federal Register, arXiv), none used before. SHA-256 starting with 0 to 4: learning; 5 or 6: dev; 7 to f:
test. Four font families not used before: Poppins, Lato, PT Serif, Crimson Text.

Runs, each once, on the network frozen after this training:
- **E1f** (H1f to H5f): the rules of E1c on the new fonts, stream 9000.
- **E3c** (H10c), **E5b** (H13b, H14b), **E6b** (H15b, H16b): the rules of E3, E5 and E6 again.
- **E4c** (H11c, H12c, H17c): the rules of E4b with new words. Textures of 0.08 and 0.12 are above the floor and
  are reported without a rule.
- **E7**, the test files, first 5 pages: **H6b** at most 0.5% of words wrongly flagged; **H7b** at most 10% of files with a
  false alarm; **H8b** at least 95% of planted facts found. Alarms are checked by eye as in E2.
- **E8**, published tools on exactly the files of E7, with default settings unless noted: opendataloader-pdf (every
  filter on), themostvexingparse/pdf-injection-scanner, wppoland/hidden-text-detector, Andy8647/pdf-injection-scanner and
  PhantomLint (its analyser set to report any hidden text). A planted fact counts as found if half of its words are in what
  a tool reports or removes. Alarms of all tools follow one rule (3 words, 10 letters or digits), and what a tool itself marks
  as low severity is not an alarm. Every alarm is checked by eye without showing which tool raised it.
  - **H18** Sightline finds more planted facts than every other tool.
  - **H19** Every tool that finds at least 85% of the planted facts has at least as many files with a false alarm as Sightline.

**The finish line.** After these runs the network and scanner are final. Whatever the verdicts are, they are published,
1.1 is released and the project is closed. Code that breaks gets fixed; nothing is tuned again.
