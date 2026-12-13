# The benchmark: what the reader actually gets right

This folder measures the app on prescription pages it has never seen, and prints
one table of real numbers. It does not fix anything. If a page fails, the
failure is what gets reported.

```bash
python3 evals/run_benchmark.py            # build the corpus if needed, then measure
python3 evals/run_benchmark.py --repeat 2 # run it twice and compare the counts
```

The corpus is built on the first run and kept in `evals/corpus/` (not committed:
rebuild it with the seed and it is byte for byte the same). Results land in
`evals/results/latest.json` and `latest.md`.

## What a run does

Every image goes through the same two HTTP calls the browser makes:

1. `POST /extract-text` with the image, for the OCR text;
2. `POST /api/v1/analysis/prescription` with that text, for the medicines and
   the interaction cards.

Nothing reaches into the modules behind the routes, so a number here is a number
the app produces. The pipeline is not modified to make the numbers look better.

## The corpus

72 images and 332 printed medicine lines, built by `build_corpus.py` from
one seed (default `20261214`). Every medicine line is drawn from a real product row
in `data/roshtaty_medicines.db`, so the right answer is a row, not an opinion.

**Formats** (`--formats`): a hospital letterhead with a footer block, a clinic
pad with a printed header and footer, plain paper with no header at all, a small
pharmacy counter slip, a digital printout in monospace, a letterhead page
photographed at an angle on a desk, a clinic pad photographed by hand with a
thumb on the sheet, and the two sample prescriptions the demo button shows.

**Variants** (`--variants`), one image of each per format:

| variant | face | script |
| --- | --- | --- |
| `en_serif` | Libre Baskerville | Latin, serif |
| `en_sans` | Open Sans | Latin, sans |
| `en_mono` | JetBrains Mono | Latin, monospace |
| `en_hand_caveat` | Caveat | Latin, handwriting style |
| `en_hand_patrick` | Patrick Hand | Latin, handwriting style |
| `ar_naskh` | Noto Naskh Arabic | Arabic, naskh |
| `ar_ruqaa` | Aref Ruqaa | Arabic, ruqaa |
| `ar_hand_gulzar` | Gulzar | Arabic, nastaliq (handwriting style) |
| `mixed_ar_en` | Open Sans + Noto Naskh | Arabic and Latin on one page, with a scribbled correction |
| `messy_multi` | Open Sans | repeats, unclear strengths, a scribbled correction |

On top of that, each page varies its type size, ink darkness, line spacing and
paper tint from the seed. Photographed formats get a keystone perspective, a
desk or a hand, uneven light, blur and JPEG loss.

## What the columns mean

| column | meaning |
| --- | --- |
| images | pages in the group |
| lines detected | OCR lines the line filter labelled "medicine", as the app reports them |
| lines resolved | of those, the ones the matcher gave a product to |
| correct product | the product printed on that line: same brand, same dosage form, same strength |
| wrong product | a product that is not the one printed on that line |
| duplicate findings | a second or later conflict card for the same rule and the same products |
| false conflicts | a card the medicines printed on the page do not support |
| s/image | wall clock for both requests, averaged over the group |

`correct + wrong = lines resolved`. A card that repeats a true one counts as a
duplicate, not also as a false conflict, so the two never count the same card
twice. "Correct product" uses the same rule as
`backend/tools/evaluate_matcher.py`: brand tokens must match, the dosage form
family must match, and the strength the page names must match (a strength inside
the product name counts). When the page names no strength, or names an unclear
one, any row of that brand and form is right.

The report also prints what the pages contained: printed lines, how many were
answered correctly, how many lines the filter called medicine that are not on
the prescription at all, and how many conflict cards the pages should have
produced.

## What the numbers do not mean

- **The handwriting variants are typefaces, not doctors' hands.** Caveat,
  Patrick Hand and Gulzar are cleaner than a real prescription. Treat the
  handwriting rows as an upper bound; the honest evidence for real handwriting
  is still `data/training/hand_transcribed_prescription_lines.jsonl`: three lines
  transcribed by hand from his own prescription, which the reader itself cannot
  read (0 of 3 medicines). They are ground truth, not reader output.
- **The numbers belong to one OCR install.** Tesseract's version and its
  traineddata change the text, and the table changes with it. The header of
  every run prints the Tesseract version, `OCR_LANG` and the languages that were
  available. Arabic pages only work when `ara.traineddata` is installed
  (`--ocr-lang eng+ara`); with English only they come back as Latin noise.
- **It is one corpus, not a distribution over all prescriptions.** The pages are
  built from the products in the database, so the benchmark says nothing about
  drugs that are not in it.
- **It measures the reader, not the database.** A line naming a product the
  database does not carry can only be answered wrongly; the demo samples show
  this, and their notes in `build_corpus.py` say which row is missing.
- **Timing is a single machine.** `s/image` is useful for spotting a format that
  is slow (the photographed pages are), not as a promise.

## Fonts

All eight faces are vendored in `evals/fonts/` with the SIL Open Font License
text they ship under, because the corpus has to render the same on a machine
that has none of them installed. `tests/test_evals_corpus.py` fails if a font
file or its licence is missing. Each family's source is recorded in
`build_corpus.FONTS`.

## Tests

```bash
python3 -m pytest tests -q
```

The corpus tests check that the same seed gives the same images, that every
font is licensed and renders, and that every printed line names a product the
database has. The judge tests feed invented pipeline answers through the
counting: a right answer, a wrong strength, a strength inside the name, a
duplicated card, an unsupported card.

## Adding a case

Add a format to `FORMATS` and a function to `PAPER_LAYOUTS` or `PHOTO_LAYOUTS`
in `build_corpus.py`, or a variant to `VARIANTS` with a font from `FONTS`. Bump
nothing: the seed and the image ids carry the reproducibility, and the manifest
records the sha256 of every image so a run can be tied to the pages it read.
