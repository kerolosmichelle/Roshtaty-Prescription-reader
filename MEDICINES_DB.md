# Medicine database (starter dataset)

`data/roshtaty_medicines.db` is a SQLite dataset that maps medicine names to products, dosage forms, ingredients, label-quoted dosing frequency and label-quoted interaction pairs. It exists so the app can recognise a medicine name in OCR text and show what that name refers to.

It is a name index, not a medical authority. The data is assembled from public sources, no pharmacist has reviewed it, and it is not a prescribing authority. A match from this database says which product the text probably names. It is not a decision, a dose recommendation, proof of registration, or a substitute for the prescription, the package insert and the pharmacist.

Nothing in the app reads this file yet. `backend/medicines_lookup.py` is the only code that opens it, and that module is standalone: it does not import the OCR, parser, predictor or Flask code, and it opens the database read-only.

## Files

| File | What it is |
| --- | --- |
| `data/roshtaty_medicines.db` | The database |
| `backend/medicines_lookup.py` | Standalone, read-only lookup: OCR text in, matching medicines out |
| `MEDICINES_DB.md` | This page |

## The two tiers

| Tier | Table | Products | Source | Retrieved | Source snapshot |
| --- | --- | --- | --- | --- | --- |
| Community | `rx_medicines` | 3,067 | github.com/karem505/egyptian-drug-database (CC0 per its README) | 2026-12-12 | June 2026 |
| Official EDA | `rx_eda_products` | 11,703 | Snapshot of the Egyptian Drug Authority registered-drugs grid, github.com/MoaazSalter/egypt_drug_database | 2026-12-12 | 2026-04-26 (commit date) |
| Both | `v_rx_products` (view) | 14,770 | | | |

The tiers are kept in separate tables so they cannot be mixed by accident. `v_rx_products` unions them and puts a `tier` column on every row, so one query reads both without losing which is which:

```sql
SELECT tier, name, form_code, source_name FROM v_rx_products WHERE name LIKE 'Concor%';
```

The community tier carries composition (which ingredients a product contains). The official tier carries names and dosage forms only, because the snapshot it comes from keeps just those two columns.

## Tables

**Products**

- `rx_medicines`: one row per community product. `brand_name`, `brand_name_ar`, `form_id`, `strength_text`, `pack_text`, `manufacturer`, `raw_registry_name` (the registry line it was parsed from), `source_id`.
- `rx_eda_products`: one row per official product. `trade_name`, `trade_name_norm` (matching key), `dosage_form_raw` (the grid string), `form_id`, `source_id`, `retrieved_at`, `snapshot_date`, `eda_row_count` (grid rows folded into this product).
- `rx_eda_form_map`: all 616 raw dosage-form strings, the form code each maps to, the rule that decided it, and how many rows used it, so the mapping is auditable rather than hidden in code.
- `rx_product_matches`: official-to-community pairs with `match_method`, `strength_agrees` and `candidate_count`.

**Composition**

- `rx_ingredients`: 106 ingredient names with the FDA search name used for label lookups and a drug class.
- `rx_medicine_ingredients`: which ingredients each community product contains.

**Dosage forms and timing**

- `rx_dosage_forms`: 32 form codes with English and Arabic names and a route.
- `rx_frequency_options`: 12 dose timings (once daily, twice daily, three times daily, four times daily, every 4 hours, at night, morning, before food, after food, with food, as needed, every 4 to 6 hours).
- `rx_ingredient_frequency`: a timing tied to an ingredient (and sometimes a form) only where the phrase appears in a label, with the quoted sentence as evidence.

**Taken together**

- `rx_pairs_avoid` (13 pairs): a verbatim sentence from the contraindications section of one drug's label that names the other drug.
- `rx_pairs_caution` (225 pairs): a verbatim sentence from the drug interactions section, where no contraindications sentence in either label names the pair.
- `rx_ingredient_interactions` (242 rows): the earlier, unclassified version of the same idea.

**Provenance and gaps**

- `rx_sources`: one row per source with URL, licence, retrieval date and a note.
- `rx_data_gaps`: 23 written notes on what the dataset does not cover, stored next to the data instead of only in this page.

Every table is small enough to read with `sqlite3` directly:

```bash
sqlite3 data/roshtaty_medicines.db "select tier, name, form_code from v_rx_products limit 10"
sqlite3 data/roshtaty_medicines.db "select * from rx_data_gaps"
```

## Looking up medicines from OCR text

```python
from backend.medicines_lookup import lookup

matches = lookup("Rx: Augmentin 1 gm tab 1x2, Panadol 500 mg 1x3")
for match in matches:
    print(match["tier"], match["brand_name"], match["generic_name"], match["confidence"])
```

`lookup(ocr_text, db_path=None, min_confidence=0.85, limit=5)` returns a list of matches, best first, and returns `[]` when nothing clears the confidence limit. From the command line:

```bash
python backend/medicines_lookup.py "Augmentin 1 gm" --min 0.85 --limit 5
```

Each match is a dict:

| Field | Meaning |
| --- | --- |
| `tier` | `community` or `official_eda` |
| `product_id` | Row id inside that tier's table |
| `brand_name`, `brand_name_ar` | Product name as stored |
| `generic_name` | Ingredient names joined with commas, or `None` |
| `generic_name_from` | Where the composition came from: the product itself, or a linked community product |
| `dosage_form`, `strength`, `manufacturer`, `source` | Product details |
| `confidence` | 0 to 1, how sure the matcher is |
| `matched_on` | `brand` or `generic`: which kind of name matched |
| `match_type` | `exact`, `exact_phrase`, `brand_family` or `fuzzy` |
| `matched_text` | The piece of the OCR text that produced the match |
| `strength_confirmed`, `form_confirmed` | Whether the text also mentioned the strength or the dosage form |
| `other_pack_sizes` | How many other rows share this brand, form and strength (pack sizes collapse into one line) |

How the matcher works, in short:

- The OCR text is normalised (case, punctuation, Arabic letter variants such as أ/ا and ى/ي, Arabic diacritics) and cut into runs of one to three words. Runs that are only numbers or dose counts are dropped, so "500 mg" never matches a product name.
- Each run is compared with every trade name, Arabic trade name and generic name in both tiers. An exact name scores 1.0. A run that starts a longer name (`PANADOL` against `PANADOL ADVANCE`) scores 0.90 as a brand family match. Anything else is scored by character similarity and has to clear the limit on its own.
- A strength or dosage form mentioned in the text adds 0.03 each, which is why "Augmentin 1 gm tab" ranks the 1 g tablet above the 375 mg one.
- Matches below the limit are dropped. Unrecognised text, or a medicine the database does not contain, returns an empty list instead of a near miss. `min_confidence` is the knob: lower it to see more guesses, raise it to see fewer.
- When the database has the `v_rx_products` view the matcher reads both tiers through it; on a database without the view it reads `rx_medicines` alone. Community rows rank first when confidence ties, because they carry composition.
- The connection is opened with `mode=ro` and `PRAGMA query_only`, so the module cannot write to the file.

## Where the data comes from

`rx_sources` records each source with URL, licence and retrieval date (2026-12-12):

- **egyptian-drug-database (karem505)**, https://github.com/karem505/egyptian-drug-database, CC0-1.0 per its README. A community-maintained, registry-derived list of Egyptian brands with composition and route. It is not an official EDA file, and its prices and market status are not included.
- **openFDA drug label API**, https://api.fda.gov/drug/label.json, public FDA data. Used only for quoted label sentences: the dosage phrase behind each frequency row, and the interaction or contraindication sentence behind each pair row.
- **EDA registered-drugs grid snapshot**, https://github.com/MoaazSalter/egypt_drug_database (file `drugs_info.csv`, commit `b55926c`). Trade name and dosage form as captured from the EDA search grid at eservices.edaegypt.gov.eg, committed 2026-04-26 and not updated since. The EDA service itself needs a captcha and has no API or bulk export, so it was not scraped here. That snapshot repository states no licence, and the terms for reusing it are unresolved, which matters before this database is published with the site.

Product rows keep the name they were parsed from, so any row can be traced back to its source line.

## Matching official products to community products

`rx_product_matches` lines the tiers up on trade name plus dosage form, strongest pass first:

| Method | Official products | What it means |
| --- | --- | --- |
| `exact_name_form` | 1 | Identical name text and same form |
| `base_name_form_strength` | 874 | Same brand and form, and every strength printed in the official name also appears in the community name |
| `base_name_form` | 857 | Same brand and form, strength not confirmed (the official name often prints none) |

1,732 official products have a community twin and 2,189 pairs are stored. 342 official products match more than one community row, and `candidate_count` makes that ambiguity visible instead of picking silently. Only one pair is an exact name match, because the EDA grid prints the bare product name while the community dataset prints the whole pack line.

Two readings to avoid: an official product with no community twin is not new to Egypt, it just is not in the curated subset. A community product with no official twin is not deregistered, it may simply be missing from an eight-month-old snapshot.

## What this database cannot do

Read `rx_data_gaps` in the database for the same notes next to the data. In short:

- **Composition covers the community tier only.** 0 of 11,703 official products carry an ingredient of their own. 1,732 inherit one through a match, and 9,971 have none anywhere in this file. Strength is not inherited from a match either.
- **Frequency is ingredient level, not brand level.** A timing is stored only when the phrase appears in a US label's dosage text. US labels can differ from Egyptian labels and Egyptian prescribing, and ingredients without a US label (nifuroxazide, trimetazidine and others) have no frequency rows at all. A stored frequency is not "how this medicine is taken".
- **Interaction pairs are label mentions, not verdicts.** An avoid row means one label's contraindications section names the other drug. A caution row means its interactions section does. The sentence is stored as evidence and the severity lives in that sentence, not in a classified field. A missing pair is not evidence of safety, class wording ("NSAIDs", "ACE inhibitors") is not expanded to specific drugs, only one US label per generic was read, and 16 ingredients had no label read at all.
- **No prices.** The EDA record page has a price status field, not a price value. Neither tier carries an Egyptian price, so the app cannot show or compare prices from here.
- **No registration proof.** Registration, licence status, expiry, applicant, registration number, pack details and route are not in the snapshot. Presence in this file is not proof that a product is registered or still sold; that can only be confirmed on the official EDA record page.
- **Name coverage is a snapshot.** The official tier is the EDA grid as of April 2026, and the scraper skips the last row of every results page. Products registered or deregistered since are missing or stale, and a missing brand simply returns no match.
- **Not reviewed.** No pharmacist has checked these rows. Treat every match as a candidate for a human to confirm.

## Known issue in the community tier

Four community rows are filed as `ointment` when they are tablets: `AWADIST JOINT 665 MG 20 F.C. TABS.`, `PANADOL JOINT 18 ER TABS. (N/A)`, `PANADOL JOINT 24 ER TABS.` and `STOPADOL JOINT 650 MG 30 EXT. REL. TABS.` The community build's form parser matched the letters "OINT" inside "JOINT". The rows are left as they are, so those four cannot match their official twins either, because matching needs the form to agree. A later rebuild should tighten that rule.

## Adding or rebuilding

The database is one file built by plain Python over the sources above, so it can be rebuilt or extended without touching the app. If rows are added, add the `rx_sources` row, keep the raw name each product was parsed from, and add a line to `rx_data_gaps` for anything the new source does not cover. Then run the lookup module against the new file to confirm the matcher still behaves:

```bash
python backend/medicines_lookup.py "Augmentin 1 gm" --db data/roshtaty_medicines.db
```
