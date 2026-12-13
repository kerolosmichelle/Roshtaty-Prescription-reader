# Evaluation set for the medicine matcher

This folder holds a large set of OCR-style prescription lines, each with the
product it was built from, and the scripts that build the set and measure the
matcher on it. The matcher is `backend/services/rx/fuzzy_match.py`, the same
code the API calls.

| file | what it is |
| --- | --- |
| `ocr_eval_train.jsonl.gz` | 80,000 cases, mangling seed 20261213 |
| `ocr_eval_heldout.jsonl.gz` | 20,000 cases, mangling seed 777001 |
| `real_prescription_lines.jsonl` | the three lines from his own handwritten prescription |
| `ocr_eval_sample.csv` | 300 cases as a spreadsheet, for eyeballing |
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

## The real prescription lines

`real_prescription_lines.jsonl` holds the three items from the handwritten
prescription photo he sent on 13 December 2026, with the product row each one
means. They are in the file as written on the photo, not mangled.

An earlier prescription, read out on 25 November 2026 (Angiflash, Stopadol Cold,
Evastine), is not in the set. Angiflash is not in the database at all, and the
raw handwritten text of that prescription was never recorded, so there is
nothing to score a line against.

## Results

<!-- filled in from results/summary.md after the run -->
