#!/usr/bin/env python3
"""Build an Arabic evaluation slice for the medicine matcher.

Every case is one Arabic prescription line written for a product that is really
in data/roshtaty_medicines.db, in the shape an Egyptian prescription has: the
Arabic brand name, an Arabic dosage form, the strength in Arabic-Indic digits
with the Arabic unit, an Arabic frequency, often a duration and an instruction.

The damage is the damage Arabic OCR actually makes: the letter variants a
different keyboard or a second reading gives (أ -> ا, ة -> ه, ى -> ي). It is not
the Latin damage the big set uses, because an Arabic line never carries it.

Only the community tier has Arabic names, so the slice only covers those rows.
The official EDA tier has no Arabic name column at all (see MEDICINES_DB.md),
which is the reason an Arabic line can only reach a product that has one.

Usage:
    python3 backend/tools/build_arabic_eval_set.py --out data/training
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import os
import platform
import random
import re
import sqlite3
import sys

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO_ROOT = os.path.dirname(BACKEND_DIR)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from services.rx import normalize  # noqa: E402

DEFAULT_DB = os.path.join(REPO_ROOT, "data", "roshtaty_medicines.db")
DEFAULT_OUT = os.path.join(REPO_ROOT, "data", "training")

TOTAL_CASES = 5000
SEED = 20261213

ARABIC_VARIANTS = [("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ى", "ي"), ("ة", "ه"), ("ؤ", "و"), ("ئ", "ي")]
ARABIC_LETTER = re.compile(r"[\u0621-\u064a]")
LATIN_DIGITS = "0123456789"
ARABIC_DIGITS = "٠١٢٣٤٥٦٧٨٩"

# The dosage form as it is written on an Arabic prescription.
ARABIC_FORM_WORDS = {
    "tablet": ["قرص", "أقراص"],
    "capsule": ["كبسولة", "كبسولات"],
    "syrup": ["شراب"],
    "suspension": ["معلق"],
    "drops": ["نقط", "قطرة"],
    "eye_drops": ["قطرة"],
    "ear_drops": ["قطرة"],
    "cream": ["كريم"],
    "ointment": ["مرهم"],
    "gel": ["جل"],
    "lotion": ["لوشن"],
    "injection": ["أمبولة", "حقنة"],
    "vial": ["فيال"],
    "ampoule": ["أمبولة"],
    "suppository": ["لبوس", "تحاميل"],
    "sachet": ["أكياس"],
    "solution": ["محلول"],
    "spray": ["بخاخ"],
    "inhaler": ["بخاخ"],
    "patch": ["لاصقة"],
}

# Strength units in Arabic, keyed by the unit the database writes.
ARABIC_UNITS = {"MG": "مجم", "MCG": "ميكروجرام", "G": "جم", "GM": "جم", "ML": "مل", "IU": "وحدة", "%": "%"}

FREQUENCIES = ["٣ مرات يوميا", "مرتين يوميا", "مرة يوميا", "كل ٨ ساعات", "كل ١٢ ساعة", "كل ٦ ساعات", "٤ مرات يوميا"]
DURATIONS = ["لمدة ٥ أيام", "لمدة ٧ أيام", "لمدة ١٠ أيام", "لمدة أسبوع", "لمدة أسبوعين", "لمدة شهر"]
INSTRUCTIONS = ["بعد الأكل", "قبل الأكل", "على الريق", "قبل النوم"]


def to_arabic_digits(text: str) -> str:
    return text.translate(str.maketrans(LATIN_DIGITS, ARABIC_DIGITS))


def brand_key(name: str) -> str:
    """The name as the matcher sees it: name tokens only, folded and de-leeted."""
    return " ".join(normalize.name_tokens(name or ""))


def arabic_brand(name_ar: str) -> str | None:
    """The Arabic brand part of a database name, as a prescription would carry it.

    The Arabic column often has the pack and the form transliterated onto the
    name ("أدول 24 كابليتس"). The brand is the first word with Arabic letters
    that is long enough to be a name.
    """
    for word in (name_ar or "").replace("/", " ").split():
        if ARABIC_LETTER.search(word) and len(word) >= 4:
            return word
    return None


def strength_in_arabic(row: dict, rng: random.Random) -> str | None:
    strength = (row["strength_text"] or "").strip().split("+")[0].replace(" ", "")
    if not strength:
        return None
    match = re.match(r"(\d+(?:[.,]\d+)?)([A-Za-z%]+)", strength)
    if not match:
        return None
    number, unit = match.group(1), match.group(2).upper()
    arabic_unit = ARABIC_UNITS.get(unit)
    if not arabic_unit:
        return None
    if rng.random() < 0.3:
        number = number.replace(".", ",")
    return f"{to_arabic_digits(number)} {arabic_unit}"


def load_pool(db_path: str) -> list[dict]:
    conn = sqlite3.connect("file:" + os.path.abspath(db_path) + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    pool: list[dict] = []
    for row in conn.execute(
        """
        SELECT tier, product_id, name, name_ar, form_code, form_name, strength_text
        FROM v_rx_products
        WHERE name_ar IS NOT NULL AND name_ar <> ''
        ORDER BY tier, product_id
        """
    ):
        item = dict(row)
        brand = arabic_brand(item["name_ar"])
        key = brand_key(item["name"])
        if not brand or not key:
            continue
        item["arabic_brand"] = brand
        item["brand_key"] = key
        item["form_family"] = normalize.form_family(item["form_code"])
        pool.append(item)
    conn.close()
    return pool


def arabic_variant(text: str, rng: random.Random) -> str:
    spots = [(index, ch) for index, ch in enumerate(text) if ch in dict(ARABIC_VARIANTS)]
    if not spots:
        return text
    index, ch = rng.choice(spots)
    return text[:index] + dict(ARABIC_VARIANTS)[ch] + text[index + 1 :]


def build_case(row: dict, index: int, rng: random.Random) -> dict:
    name = row["arabic_brand"]
    ops: list[str] = []
    for _ in range(rng.choice([0, 1, 1, 2])):
        changed = arabic_variant(name, rng)
        if changed != name:
            name = changed
            ops.append("arabic_variant")

    context: list[str] = []
    line = name

    form_words = ARABIC_FORM_WORDS.get(row["form_code"]) or ARABIC_FORM_WORDS.get(row["form_family"] or "")
    if form_words and rng.random() < 0.85:
        form = rng.choice(form_words)
        line = f"{line} {form}"
        context.append(f"form:{form}")

    strength = strength_in_arabic(row, rng)
    if strength and rng.random() < 0.6:
        line = f"{line} {strength}"
        context.append("strength")

    if rng.random() < 0.6:
        frequency = rng.choice(FREQUENCIES)
        line = f"{line} {frequency}"
        context.append(f"frequency:{frequency}")

    if rng.random() < 0.35:
        duration = rng.choice(DURATIONS)
        line = f"{line} {duration}"
        context.append(f"duration:{duration}")

    if rng.random() < 0.25:
        instruction = rng.choice(INSTRUCTIONS)
        line = f"{line} {instruction}"
        context.append(f"instruction:{instruction}")

    return {
        "id": f"arabic-{index:06d}",
        "split": "arabic",
        "source": "synthetic",
        "mode": "arabic",
        "line": " ".join(line.split()),
        "ops": ops,
        "context": context,
        "severity": len(ops),
        "seed": SEED,
        "truth": {
            "tier": row["tier"],
            "product_id": row["product_id"],
            "brand": row["name"],
            "brand_key": row["brand_key"],
            "form_code": row["form_code"],
            "form_family": row["form_family"],
            "strength": row["strength_text"],
            "arabic_name": row["name_ar"],
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the Arabic evaluation slice.")
    parser.add_argument("--db", default=DEFAULT_DB, help="medicine database")
    parser.add_argument("--out", default=DEFAULT_OUT, help="folder for the generated set")
    parser.add_argument("--total", type=int, default=TOTAL_CASES, help="how many cases")
    parser.add_argument("--seed", type=int, default=SEED, help="seed for the mangling")
    parser.add_argument("--sample", type=int, default=150, help="how many cases to write as a CSV sample")
    args = parser.parse_args()

    os.makedirs(args.out, exist_ok=True)
    pool = load_pool(args.db)
    if not pool:
        print("no product in the database carries an Arabic name", file=sys.stderr)
        return 2

    rng = random.Random(args.seed)
    cases: list[dict] = []
    for index in range(args.total):
        row = pool[index % len(pool)]
        case_rng = random.Random(f"{args.seed}:{index}")
        cases.append(build_case(row, index, case_rng))

    path = os.path.join(args.out, "arabic_eval_heldout.jsonl.gz")
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        for case in cases:
            handle.write(json.dumps(case, ensure_ascii=False, sort_keys=True))
            handle.write("\n")

    sample_path = os.path.join(args.out, "arabic_eval_sample.csv")
    with open(sample_path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "line", "true_brand", "true_arabic_name", "true_form", "true_strength", "ops", "context"])
        step = max(1, len(cases) // max(1, args.sample))
        for case in cases[::step][: args.sample]:
            truth = case["truth"]
            writer.writerow(
                [
                    case["id"],
                    case["line"],
                    truth["brand"],
                    truth["arabic_name"],
                    truth["form_family"],
                    truth["strength"] or "",
                    " ".join(case["ops"]),
                    " ".join(case["context"]),
                ]
            )

    with open(args.db, "rb") as handle:
        digest = hashlib.sha256(handle.read()).hexdigest()

    manifest = {
        "generated_by": "backend/tools/build_arabic_eval_set.py",
        "database": os.path.relpath(os.path.abspath(args.db), REPO_ROOT),
        "database_sha256": digest,
        "file": os.path.basename(path),
        "cases": len(cases),
        "pool_products": len(pool),
        "seed": args.seed,
        "python": platform.python_version(),
        "note": (
            "Only the community tier carries Arabic names. Every case is built from a "
            "row that has one, so this slice measures the Arabic path only."
        ),
    }
    with open(os.path.join(args.out, "arabic_manifest.json"), "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2, sort_keys=True)
        handle.write("\n")

    print(f"{len(cases)} Arabic cases from {len(pool)} products -> {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
