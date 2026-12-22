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

<!-- final -->
