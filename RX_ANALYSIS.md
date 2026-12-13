# Prescription analysis: matching, line filter, conflicts, options

Four modules in `backend/services/rx/` that sit on top of the medicine
database. They do not import or change the OCR, the parser or the model, and
they never write to the database.

| module | question it answers |
| --- | --- |
| `normalize.py` | what is left of a line once case, punctuation, strengths, doses and dosage forms are stripped |
| `fuzzy_match.py` | which real product in the database is closest to this garbled line, and how sure are we |
| `line_filter.py` | is this line a medicine at all, or the patient, a date, the letterhead or an instruction |
| `interactions.py` | do two picked medicines conflict, per the label tables in the database |
| `substitution.py` | what else could the pharmacist look at, and does it clear the rest of the prescription |
| `pipeline.py` | the four steps in order, shaped for the API and the UI |

## Matching

OCR rarely returns a clean brand name. The matcher folds case and Arabic
letter variants, strips strength, dose and form noise, repairs digit for letter
slips (`Z1THRO`, `8ETADERM`), and then scores word spans against all 14,770
product names, brand and generic, through a trigram index.

Every line that carries a name gets a candidate. Each candidate carries a
score, a confidence band (`high` >= 0.85, `medium` >= 0.70, else `low`), what it
matched on, whether the strength and form on the line agree with the product,
and a `needs_review` flag with the reason. The raw OCR line is always kept
next to the pick, so a wrong one can be found later.

## Line filter

The matcher is only ever pointed at lines labelled `medicine`. Labelled patient
fields, bare name lines that match a labelled name, dates, letterhead and
dosing-only lines are kept out, so patient data is never matched to a drug.

## Conflicts

`rx_pairs_avoid` (label contraindications) and `rx_pairs_caution` (label drug
interactions) are checked for every pair of picked medicines. Each finding
carries the label quote, the label section, the label set id, the retrieval
date and the source URL. Two structural checks need no label text: the same
active ingredient twice, and two systemic antibiotics on one prescription.

Products the database has no ingredients for are listed as `unchecked`, not
silently passed.

## Options

For each finding the medicine whose own label documents the interaction is the
one put forward for reconsideration, and the module offers up to three products
from the same drug class that were re-checked against every other medicine and
raised nothing. When nothing clears, it says so instead of inventing a swap,
and for two antibiotics it explains that the choice depends on the infection,
which the database does not hold.

## API

```
POST /api/v1/analysis/prescription
{"text": "<raw OCR text>", "patient_name": "optional, protects a bare name line"}
```

Returns `lines`, `medicines`, `interactions`, `substitutions`, `unchecked`,
`stats` and `disclaimer`.

## What this is not

The interaction output is FDA label text for review. It is not a prescribing
authority, it is not a substitute for the pharmacist, and nothing in this
system dispenses, replaces or changes a medicine. Every response says so.

## Tests

```
python3 -m unittest discover -s backend/tests -t backend -v
```

133 tests: matching, line filter, interactions, options, pipeline and endpoint,
and 47 garbled OCR lines including the three from the handwritten prescription
(`Congestal tab`, `Zithromax tab 500mg 24`, `Betaderm Cream`).
