# Evaluation set for the medicine matcher

This folder holds a large set of OCR-style prescription lines, each with the
product it was built from, and the scripts that build the set and measure the
matcher on it. The matcher is `backend/services/rx/fuzzy_match.py`, the same
code the API calls.

| file | what it is |
| --- | --- |
| `ocr_eval_train.jsonl.gz` | 80,000 cases, mangling seed 20261213 |
| `ocr_eval_heldout.jsonl.gz` | 20,000 cases, mangling seed 777001 |
| `hand_transcribed_prescription_lines.jsonl` | three lines transcribed by hand from his own handwritten prescription (not OCR output) |
| `ocr_eval_sample.csv` | 300 cases as a spreadsheet, for eyeballing |
| `arabic_eval_heldout.jsonl.gz` | 5,000 Arabic prescription lines, from `build_arabic_eval_set.py` |
| `arabic_eval_sample.csv` | 150 of them as a spreadsheet |
| `manifest.json` | counts, seeds, database fingerprint, Python version |
| `results/` | what the last run produced |

## What one case is

One prescription line and the product row it came from:

```json
{"id": "heldout-000227", "line": "AEROC3F 400 GR CAPS 1*2",
 "ops": ["char_to_digit", "swap_adjacent", "pair_swap", "truncate_tail"],
 "context": ["form:caps", "dose:1*2"], "severity": 4,
 "truth": {"tier": "community", "product_id": 812, "brand": "Aerocef 400 mg",
           "brand_key": "AEROCEF", "form_family": "capsule", "strength": "400MG"}}
```

`brand_key` is the name reduced to the tokens that carry it: strength, dose,
dosage form and prescription shorthand removed, letters folded. It is what the
matcher compares against, so it is also what "the same product" is judged on.

## How the lines are made

The names are real. They come from `data/roshtaty_medicines.db`, read through
the `v_rx_products` view. 14,075 of the 14,770 rows have a name a prescription
line could carry, meaning 4 to 34 characters, starting with a letter, with at
least one word of four letters, and no `%`, `w/v` or `v/v`. The other 695 are
registry strings such as `0.18 % w/v SODIUM CHLORIDE & 10% w/v glucose BP 2017`
and are left out: no single product is the right answer for a line like that.

Each case starts from one of those rows and applies one to four OCR faults to
the name, then puts the rest of the line around it:

| operator | what it does | example |
| --- | --- | --- |
| `char_to_digit` | letter read as a digit | `CONGESTAL` -> `C0NGESTAL` |
| `digit_to_letter` | digit read as a letter | `500mg` -> `SOOmg` |
| `pair_swap` | letter pair read as another | `m`/`rn`, `cl`/`d`, `li`/`h` |
| `delete_char` | a letter is lost | `Congestal` -> `Congestl` |
| `duplicate_char` | a letter is doubled | `Congestal` -> `Congesstal` |
| `swap_adjacent` | two letters in the wrong order | `Plavix` -> `Plavxi` |
| `split_word` | one word becomes two | `Augmentin` -> `Augme ntin` |
| `merge_words` | two words become one | `Beta derm` -> `Betaderm` |
| `truncate_tail` | the end of the name is cut | `Betaderm` -> `Betader` |
| `case_mix` | random case inside the name | `ToRsEreTic` |
| `dot_noise` | a full stop or comma inside | `Ozurdex` -> `Ozurde,` |
| `arabic_variant` | an Arabic letter written another way | `أ` -> `ا`, `ة` -> `ه` |

Around the name, in the order a prescription carries them: the dosage form word
(`tab`, `caps`, `syr`, `cream`, sometimes glued to the name), the strength from
the row, a frequency (`1x2`, `1 x 3`), a pack count (`24`), and sometimes a
piece of OCR debris (`Z A4 S`, `x2`, `S.A`). About 2% of cases use the Arabic
name with an Arabic letter variant instead of the Latin mangling.

Every case is generated from a seed, so the same command always produces the
same file:

```bash
python3 backend/tools/build_ocr_eval_set.py --out data/training
```

The train and held-out splits use different mangling seeds (20261213 and
777001), so a line in the held-out split is not the same string as a line in the
train split even when it starts from the same product.

## Run the matcher over it

```bash
python3 backend/tools/evaluate_matcher.py --split both
python3 backend/tools/evaluate_matcher.py --split heldout --jobs 4     # more processes
python3 backend/tools/evaluate_matcher.py --split heldout --sample 5000  # quick pass
```

The script answers every case, compares the pick with the row the line was built
from, and writes `results/<split>_results.json`, `results/<split>_summary.md`,
`results/worst_failures_<split>.csv` and, for both splits together,
`results/summary.md`. Answers are appended to `results/_raw/<split>.jsonl` as
they are produced, so a run can be stopped and continued with `--max-seconds` and
`--resume` behaviour without losing work. Delete `_raw/` or pass `--rebuild` to
start again.

## How a pick is scored

The database holds the same product more than once: one row per pack size, and
one registry row per official listing. So "correct" is counted at three levels.

| level | meaning |
| --- | --- |
| `exact_row` | the exact row the line was built from |
| `right_product` | same brand, same dosage form, and the strength the line names |
| `right_brand` | same brand, whatever the form |

`right_product` is the headline. A dosage form or a strength is only required
when the line itself carries one, so a line with no form word is not marked
wrong for landing on another form of the same brand.

`precision` is the share of picks that are right. The band numbers are the ones
that matter in use: the matcher always answers, so the useful question is how
often a `high` band answer is right, and how often it asks for review.

## What this measures and what it does not

It measures one thing: given a line that has been damaged the way OCR damages
text, how often does the matcher land on the product the line was made from.

It does not measure clinical accuracy. Nothing here says a medicine is right for
a patient, that a dose is right, or that two medicines are safe together.

It does not measure the OCR engine. The set never touches Tesseract or
PaddleOCR: the damage is generated, not read off an image. Measuring OCR would
need real prescription images with the text labelled by a person, and that data
does not exist here.

It does not measure real handwriting. The only real handwriting in this folder is
three lines, and three lines is an anecdote, not a measurement.

It says nothing about whether the database itself is right. A line is scored
against the row it was built from, so a wrong row in the database is a wrong
answer that this set calls correct.

## Why the score is probably optimistic

The mangling rules are the ones the matcher was built to survive: digit for
letter (`Z1THRO`), split and merged words, glued strengths, trailing debris.
A set generated by the same rules the matcher was tuned on flatters it. The
held-out split with a different seed only removes memorisation of exact strings;
it does not remove that overlap, because both splits use the same rules.

So read the held-out number as an upper bound, and read the two tables that
break it down as the honest part:

- accuracy by operator, which shows which damage the matcher actually handles
- accuracy by number of edits, which shows how fast it falls apart

The number that would mean something for the product is the same measurement on
real prescription photos with the lines labelled by a pharmacist. That set does
not exist yet.

## The hand-transcribed prescription lines

`hand_transcribed_prescription_lines.jsonl` holds three items read off the
handwritten prescription photo he sent on 13 December 2026, with the product row
each one means. They are in the file as written on the photo, not mangled.

**What produced them: a person, not the reader.** The file used to be called
`real_prescription_lines.jsonl` and its rows said `"source": "real_prescription"`,
which read as if the OCR engine had returned those strings. It did not. On that
photo, measured on 13 December 2026: plain Tesseract with no preprocessing
returns 30 lines of debris, the reader before this work returns 16, and the
reader with the phone-photo pipeline returns 31, in English and in English plus
Arabic; none of the three configurations produces any of these three lines, and
the reader recovers **0 of 3 medicines**. A tight crop of each handwritten line
on its own, upscaled, still gives `Ganka`, `tela eos` and `eh fe` at 0 to 22%
confidence, so the limit is Tesseract reading cursive, not page segmentation or
preprocessing. The rows now say `"source": "hand_transcription"` and carry a
`provenance` field; the file name says it too.

What this affects, so the record is honest:

- `results/real_results.json`, `results/real_summary.md` and
  `results/worst_failures_real.csv` were produced from these three lines before
  the rename. They describe how the matcher handles three hand-written lines. They
  are left as they were, and they say nothing about what the reader can read.
- `backend/tests/test_pipeline.py::test_the_three_real_lines_are_matched` and the
  `test_garbled_ocr.py` cases commented as "real line 1/2/3" still test the
  matcher, which is what they are for. Their premise, that these strings came out
  of the reader, was wrong; the tests are not.
- `evals/README.md` pointed at the old file name as the honest evidence for real
  handwriting. It now says what the file is.
- `backend/tools/evaluate_matcher.py --split real` still runs these lines, and now
  prints a line saying they were transcribed by hand.

An earlier prescription, read out on 25 November 2026 (Angiflash, Stopadol Cold,
Evastine), is not in the set. Angiflash is not in the database at all, and the
raw handwritten text of that prescription was never recorded, so there is
nothing to score a line against.

## Results

Run on 13 December 2026 against the matcher in this branch. The held-out split is
all 20,000 cases. The train number comes from a fixed random sample of 10,000 of
the 80,000 train cases (sample seed 424242): the machine that ran it had one
core, and the full run is
`python3 backend/tools/evaluate_matcher.py --split both`.

| split | cases | right product | exact row | right brand |
| --- | --- | --- | --- | --- |
| held-out | 20,000 | 76.6% | 56.7% | 86.5% |
| train | 10,000 | 76.4% | 57.0% | 86.6% |

The two splits agree within half a point. That is the result to look at: the
matcher does no better on the strings its rules were tuned against than on the
held-out ones, so there is no sign of it having memorised the set.

Confidence bands, held-out:

| band | share of lines | precision |
| --- | --- | --- |
| high | 46.7% | 84.8% |
| medium | 51.4% | 71.0% |
| low | 1.9% | 26.9% |

When the matcher says high, it is right about six times in seven. On the 42.3%
of lines where it does not ask for review at all, it is right 91.3% of the time.

Accuracy by number of edits on the line, held-out: 1 edit 82.3%, 2 edits 75.0%,
3 edits 71.2%, 4 edits 65.8%. The damage it handles worst is a swapped pair
(65.0%), a digit read for a letter (65.1%), a letter pair read as another
(69.0%) and a dropped letter (69.4%); the easiest is a changed case (80.7%).

Failures over the 20,000 held-out cases: wrong drug 1,502, wrong strength 1,289,
near miss on the brand 1,188, wrong form 702, no candidate 6. The worst of them
are in `results/worst_failures_heldout.csv`, confidently wrong first.

An earlier 400 case slice of the same generator, before the five matcher fixes
in this branch, scored 63.0% right product with 65.4% precision in the high band
on 77% of lines. The fixes moved both numbers, and the high band now covers
about half the lines instead of three quarters.

The three hand-transcribed prescription lines land on the right product, in the
high band, with no review flag: `results/real_results.json`. That is the matcher
working on a human's reading of a photo the reader cannot read at all.

## The Arabic slice

The big set is Latin: its Arabic cases are 36 lines out of 20,000, one letter
fold on a Latin-style line, which cannot say whether the Arabic path works.

`arabic_eval_heldout.jsonl.gz` is 5,000 Arabic prescription lines built by
`backend/tools/build_arabic_eval_set.py` from the 3,065 products that carry an
Arabic name: the Arabic brand, an Arabic dosage form, the strength in
Arabic-Indic digits with the Arabic unit, an Arabic frequency, and often a
duration and an instruction, with the letter variants Arabic OCR gives
(أ -> ا, ة -> ه, ى -> ي). Every case keeps the row it was built from, so it is
scored the same way as the big set:

```bash
python3 backend/tools/evaluate_matcher.py --split arabic
python3 backend/tools/evaluate_matcher.py --split arabic --sample 1000
```

Only the community tier has Arabic names. The official EDA tier has no Arabic
name column at all, so an Arabic line can only reach a product that has one.

| run | cases | right brand | right product | exact row |
| --- | --- | --- | --- | --- |
| before (main, fd52712, old set and old judge) | 1,000 sampled | 96.0% | 92.6% | 46.5% |
| after the Arabic work, old set and old judge | 1,000 sampled | 97.2% | 95.2% | 75.3% |
| corrected set and corrected judge, main's matcher | 5,000 | 97.7% | 95.2% | 83.3% |

The before run is the same 1,000 cases, sample seed 424242, judged by the code
on main. Before, the normaliser could not read Arabic forms or Arabic-Indic
digits, so the old judge could only compare the brand: the before number is the
brand number. The after numbers are judged on brand, form and strength, and are
higher anyway.

## Two sets, and why the numbers moved

The first version of the Latin set put a pack count on each line that was drawn
at random instead of taken from the row the line was built from, and the
database has no pack column at all (`pack_text` is empty on every row) while it
holds 230 brand+form+strength groups more than once. A count on the line could
only ask the matcher to tell apart rows the database cannot tell apart, and the
judge counted only the exact product id, so an identical duplicate row was
scored as wrong.

Both were measurement faults, not matcher faults:

- the generator no longer puts a pack count on a line;
- the judge counts a row that is identical in brand, form and strength as the
  same row, because that is the same row to a pharmacist;
- the judge reads the strength from the row the line was built from and from the
  line itself, never from the matcher's own `strength_confirmed` flag, so a
  matcher change cannot move the number by itself;
- a strength is compared in parts, so 125MG on a line matches a 125MG/5ML
  concentration.

Old set and old judge, for the record (`results/old_set/`): Latin held-out
76.6% right product, 56.7% exact row; Arabic 95.2% and 76.1%.

Corrected set and corrected judge, same matcher as main: Latin held-out 76.5%
right product, 63.0% exact row, high band 84.7% precision on 46.7% of lines;
Arabic 95.2% right product, 83.3% exact row on 5,000.

So the exact-row gain is a correction of the ruler, not a change in the reader:
the same matcher scores 63.0% and 83.3% once the set stops asking for a
distinction the database cannot make. The product did not get better tonight;
the number stopped understating it.

What the Arabic slice does not cover: real Arabic handwriting and real Arabic
OCR output. The lines are typed Arabic with generated letter faults, not a photo
read by Tesseract. The failure modes that remain are in
`results/arabic_summary.md`: a name that is only in the official tier has no
Arabic alias to match, and a line whose form word disagrees with every row of
that brand can lose to a longer name that merely contains the span.

## The OCR reader on phone photos

`ocr_images/` holds the two sample prescriptions plus five degraded versions of
each, and two sparse slips with three degraded versions each, made by
`backend/tools/build_ocr_eval_images.py`: rotated by 1.4 to 4.5
degrees, pushed into perspective, shot smaller than a scan, given a shadow
across the page, blurred, grained and JPEG compressed. Fixed seed, so the same
command always rebuilds the same set. Each image sits next to a sidecar with the
text lines it contains.

`backend/tools/evaluate_ocr.py` reads every image with the same
`read_prescription` the API calls and reports lines detected, mean confidence,
lines resolved (similarity 0.90 or better against the line the image contains)
and character error rate.

Results of the phone-photo pipeline, `ocr_baseline.json` against `ocr_new.json`:

| | before | after |
| --- | --- | --- |
| lines resolved (of 150) | 92 (61.3%) | 94 (62.7%) |
| medicine lines resolved (of 42) | 35 | 35 |
| mean confidence, photos | 72.96 | 79.23 |
| mean character error rate, photos | 0.28 | 0.28 |
| mean seconds per page | 6.63 | 4.23 |
| slowest page | 18.5 s | 8.3 s |

Where it moved: confidence up about six points and the slowest pages more than
halved, with the dim and shadowed pages improving most (32.0 to 54.2 and 37.7 to
51.5 confidence). Where it did not: the number of lines read correctly, which
was already close to the ceiling on these clean printed samples, and one tilted
page read slightly worse.

Which steps earned their place, measured one at a time on this set:

| step | what it was worth | kept |
| --- | --- | --- |
| lighting flattening | 94 lines resolved with it, 91 without | yes |
| denoise | 11 lines resolved on the three noisiest pages with it, 3 without | yes |
| deskew | injected angle recovered to within 0.6 degrees on all ten photos, 0.0 on the clean scans | yes |
| sharpen | +1 line, error rate 0.282 against 0.299, no time cost | yes |
| upscale to 2600 px | reads better than the previous 1600 px cap, and the enlarged page is what the extra passes work on | yes |

What this does not show: handwriting. Every image here is printed text, and the
reader still reads a handwritten prescription badly. A handwriting number needs
handwritten prescriptions with the text written out by hand, which the repo does
not have.

## When a page cannot be read

The reader used to report whatever it produced. On the handwritten photo that was
31 lines of debris at 46% confidence, and the matcher turned some of them into
medicines. Two gates now stand between the page and the result:

- **A line counts only if it looks like words**: at least three characters, at
  least half of them letters, at least one word of three letters or more, and a
  confidence of at least 40. Debris is dropped before the per-line re-read, so it
  costs no time, and it cannot raise the page number.
- **A page is readable only if the surviving lines carry at least 12 words of
  three letters or more.** Below that, `read_prescription` returns empty text and
  `readable: False`, and the API answers 422 "No readable text was found", which
  it already did for an empty page.

A short page is not refused outright. A pharmacist writing two medicines on a
blank slip is an ordinary prescription and it carries 3 to 6 words, so a page
under the 12-word floor is read again at a lower one: 3 words, with the reader
sure of what it has. The three outcomes are:

| outcome | when | what comes back |
| --- | --- | --- |
| `page_confidence: "high"` | 12+ words survive | the reading, nothing flagged |
| `page_confidence: "low"` | 3 to 11 words survive and mean line confidence is 75+ | the reading, every line with `needs_confirmation: true` |
| `page_confidence: "none"` | fewer than 3 words, or the reader is not sure of them | `readable: False`, empty text, 422 from the API |

The 75 is the middle of the gap between the two groups measured on this set: the
printed slips come back at 93.8 to 95.8 mean line confidence, the handwritten
page at 59. `low_confidence` on the page is the same thing as a boolean, for the
interface.

The sparse slip is a permanent case in the set (`sparse-slip-three`,
`sparse-slip-two`), drawn by the builder: three or two medicine lines on a blank
page with no letterhead, each in a clean, a flat, a tilted and an unevenly lit
version. All eight read every line, at 93.8 to 95.8 confidence and a character
error rate of 0.00, in about a second each. The two-line slip is the case that
would have been refused: 3 words, 0.95 s, both medicines back.

On the handwritten photo: `page_confidence: "none"` in English and in English
plus Arabic, at both floors. 7 words survive in English and 4 in English plus
Arabic, and neither carries the confidence the retry needs.

Where the numbers come from, over 203 lines from the 12 evaluation images plus
the handwritten page:

| group | lines | confidence min | p10 | median | max |
| --- | --- | --- | --- | --- | --- |
| lines that match a ground-truth line | 106 | 44 | 76 | 93 | 96 |
| lines that look like text but match nothing | 63 | 10 | 26 | 64 | 96 |
| lines that do not look like text (debris) | 65 | 0 | 13 | 46 | 96 |

Confidence does not separate text from debris: the debris group reaches 96% on
short tokens ("Rx" 96, "Advice" 96, and on the handwritten page "Q" 85 and "Nt"
73), while real content goes down to 44% on a dim page. Shape separates them, so
the shape test does the separating and the floor is set where it costs nothing:
40 costs no real line on the evaluation set, 45 costs one, 50 costs three, 55
costs four. Page word counts do separate cleanly: the worst printed page keeps 26
words, the handwritten page keeps 7, so the page floor sits at 12.

Effect on the printed evaluation set (`ocr_new.json` against `ocr_gated.json`):

| | before the gate | after |
| --- | --- | --- |
| lines resolved (of 150) | 94 | 94 |
| medicine lines resolved (of 42) | 35 | 35 |
| mean confidence, photos | 79.23 | 81.41 |
| mean character error rate, photos | 0.28 | 0.29 |
| mean seconds per page | 4.23 | 3.99 |

The error rate cost is real and it is all on the two dim pages (0.47 -> 0.52 and
0.57 -> 0.61), where the lines the gate drops were most of what the page had. On
a page too dark to read, the error rate now measures an emptier page.

On the handwritten photo: before the gate, 31 lines and 46.0% confidence with 0
of 3 medicines; after, `readable: False`, no lines, no medicines. Same reading,
honest number.
