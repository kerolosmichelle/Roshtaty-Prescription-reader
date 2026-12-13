#!/usr/bin/env python3
"""Build a large OCR-style evaluation set for the medicine matcher.

Every case is one prescription line that the OCR engine could plausibly return
for a product that really is in data/roshtaty_medicines.db, plus the product row
that line came from. The names are real. The damage is synthetic: the names are
mangled the way Tesseract and PaddleOCR mangle them (digit for letter, split and
merged words, dropped letters, glued strengths, trailing debris). The seed is
fixed, so the same command always produces the same set.

What this set measures is how well the matcher recovers the right product from
damaged text. It does not measure clinical accuracy, and it does not train or
measure the OCR engine, which would need real prescription images with labelled
text. See data/training/README.md.

Usage:
    python3 backend/tools/build_ocr_eval_set.py --out data/training
    python3 backend/tools/build_ocr_eval_set.py --out data/training --total 100000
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
import sqlite3
import sys

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO_ROOT = os.path.dirname(BACKEND_DIR)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from services.rx import normalize  # noqa: E402

DEFAULT_DB = os.path.join(REPO_ROOT, "data", "roshtaty_medicines.db")
MAX_NAME_LENGTH = 34
DEFAULT_OUT = os.path.join(REPO_ROOT, "data", "training")

# Characters OCR confuses inside a brand name, in both directions.
LETTER_TO_DIGIT = {"O": "0", "I": "1", "L": "1", "S": "5", "B": "8", "Z": "2", "E": "3", "A": "4", "G": "6", "T": "7"}
DIGIT_TO_LETTER = {"0": "O", "1": "I", "5": "S", "8": "B", "2": "Z", "3": "E", "4": "A", "6": "G", "7": "T"}
PAIR_SWAPS = [("m", "rn"), ("rn", "m"), ("cl", "d"), ("d", "cl"), ("li", "h"), ("h", "li"), ("u", "v"), ("v", "u"), ("c", "e"), ("e", "c"), ("i", "l"), ("l", "i"), ("f", "t"), ("t", "f"), ("n", "ri"), ("ri", "n")]

# Garbage the OCR leaves around a name on a real scan.
DEBRIS = ["Z A4 S", "x2", "t2", "S.A", "1/2", "2o", "8", "a4s", "f2", "z.a4.s", "..", "-", "O", "I", "S", "/"]

# How a pharmacist writes the frequency and the pack count on the line.
DOSES = ["1x2", "1 x 2", "1x3", "1 x 3", "2x1", "1*2", "1-0-1", "2 x 2", "x2", "1/2"]
COUNTS = ["10", "20", "21", "24", "30", "15"]

# Dosage-form words as they appear on a prescription line, keyed by form code
# with a fallback on the form family.
FORM_TOKENS = {
    "tablet": ("tab", "tabs", "tab."),
    "effervescent": ("tab", "eff tab"),
    "capsule": ("cap", "caps"),
    "syrup": ("syr", "syp"),
    "suspension": ("susp", "susp."),
    "sachet": ("sachet", "sach"),
    "cream": ("cream", "crm"),
    "ointment": ("oint", "ointment"),
    "gel": ("gel",),
    "lotion": ("lot", "lotion"),
    "drops": ("drops",),
    "eye_drops": ("drops",),
    "ear_drops": ("drops",),
    "suppository": ("supp", "supp."),
    "injection": ("inj", "amp"),
    "vial": ("vial",),
    "ampoule": ("amp",),
    "spray": ("spray",),
    "inhaler": ("inhaler",),
    "solution": ("sol",),
    "patch": ("patch",),
}


# --------------------------------------------------------------------------
# the product pool
# --------------------------------------------------------------------------


def brand_key(name: str) -> str:
    """The name as the matcher sees it: name tokens only, folded and de-leeted."""
    return " ".join(normalize.name_tokens(name or ""))


def usable_row(row: dict) -> bool:
    """A row whose name is a name a prescription line could actually carry.

    Registry rows such as "0.18 % w/v SODIUM CHLORIDE & 10% w/v glucose BP 2017"
    are real products but not brand names, and a line built from one has no
    single right answer. They are left out of the generated set.
    """
    name = (row["name"] or "").strip()
    # A line on a prescription carries the brand, not a 60 character registry
    # string, so very long registry names are left out.
    if len(name) < 4 or len(name) > MAX_NAME_LENGTH:
        return False
    if not name[0].isalpha():
        return False
    lowered = name.lower()
    if "%" in name or "w/v" in lowered or "v/v" in lowered:
        return False
    tokens = normalize.name_tokens(name)
    if not tokens:
        return False
    if not any(len(token) >= 4 and token.isalpha() for token in tokens):
        return False
    return True


def count_products(db_path: str) -> int:
    conn = sqlite3.connect("file:" + os.path.abspath(db_path) + "?mode=ro", uri=True)
    total = conn.execute("SELECT count(*) FROM v_rx_products").fetchone()[0]
    conn.close()
    return total


def load_pool(db_path: str) -> list[dict]:
    conn = sqlite3.connect("file:" + os.path.abspath(db_path) + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    pool: list[dict] = []
    for row in conn.execute(
        """
        SELECT tier, product_id, name, name_ar, form_code, form_name, strength_text
        FROM v_rx_products
        ORDER BY tier, product_id
        """
    ):
        item = dict(row)
        if not usable_row(item):
            continue
        item["brand_key"] = brand_key(item["name"])
        item["form_family"] = normalize.form_family(item["form_code"])
        pool.append(item)
    conn.close()
    return pool


# --------------------------------------------------------------------------
# mangling operators: each takes a name and returns a damaged name
# --------------------------------------------------------------------------


def op_char_to_digit(text: str, rng: random.Random) -> str:
    spots = [(i, ch) for i, ch in enumerate(text) if i >= 2 and ch.upper() in LETTER_TO_DIGIT]
    if not spots:
        return text
    index, ch = rng.choice(spots)
    return text[:index] + LETTER_TO_DIGIT[ch.upper()] + text[index + 1 :]


def op_digit_to_letter(text: str, rng: random.Random) -> str:
    spots = [(i, ch) for i, ch in enumerate(text) if i >= 2 and ch in DIGIT_TO_LETTER]
    if not spots:
        return text
    index, ch = rng.choice(spots)
    return text[:index] + DIGIT_TO_LETTER[ch] + text[index + 1 :]


def op_pair_swap(text: str, rng: random.Random) -> str:
    options = []
    for source, target in PAIR_SWAPS:
        start = 2
        while True:
            found = text.lower().find(source, start)
            if found < 0:
                break
            options.append((found, source, target))
            start = found + 1
    if not options:
        return text
    index, source, target = rng.choice(options)
    return text[:index] + target + text[index + len(source) :]


def op_delete_char(text: str, rng: random.Random) -> str:
    spots = [i for i, ch in enumerate(text) if i >= 2 and ch.isalpha()]
    if not spots:
        return text
    index = rng.choice(spots)
    return text[:index] + text[index + 1 :]


def op_duplicate_char(text: str, rng: random.Random) -> str:
    spots = [i for i, ch in enumerate(text) if i >= 2 and ch.isalpha()]
    if not spots:
        return text
    index = rng.choice(spots)
    return text[: index + 1] + text[index] + text[index + 1 :]


def op_swap_adjacent(text: str, rng: random.Random) -> str:
    spots = [i for i in range(2, len(text) - 1) if text[i].isalpha() and text[i + 1].isalpha()]
    if not spots:
        return text
    index = rng.choice(spots)
    return text[:index] + text[index + 1] + text[index] + text[index + 2 :]


def op_split_word(text: str, rng: random.Random) -> str:
    spots = []
    for word_start, word in _words(text):
        if len(word) >= 5:
            spots.append((word_start, word))
    if not spots:
        return text
    start, word = rng.choice(spots)
    cut = rng.randint(2, len(word) - 2)
    return text[:start] + word[:cut] + " " + word[cut:] + text[start + len(word) :]


def op_merge_words(text: str, rng: random.Random) -> str:
    spaces = [i for i, ch in enumerate(text) if ch == " " and i > 0]
    if not spaces:
        return text
    index = rng.choice(spaces)
    return text[:index] + text[index + 1 :]


def op_truncate_tail(text: str, rng: random.Random) -> str:
    stripped = text.rstrip()
    if len(stripped) < 6:
        return text
    drop = rng.choice([1, 1, 2])
    return stripped[: len(stripped) - drop]


def op_case_mix(text: str, rng: random.Random) -> str:
    return "".join(ch.upper() if rng.random() < 0.5 else ch.lower() for ch in text)


def op_dot_noise(text: str, rng: random.Random) -> str:
    if rng.random() < 0.5:
        return text + rng.choice([".", ",", "."])
    spaces = [i for i, ch in enumerate(text) if ch == " "]
    if not spaces:
        return text + "."
    index = rng.choice(spaces)
    return text[:index] + rng.choice([".", " .", ","]) + text[index + 1 :]


def _words(text: str):
    """(start, word) for each run of letters and digits in a name."""
    start = None
    for index, ch in enumerate(text):
        if ch.isalnum():
            if start is None:
                start = index
        else:
            if start is not None:
                yield start, text[start:index]
                start = None
    if start is not None:
        yield start, text[start:]


OPERATORS = [
    ("char_to_digit", op_char_to_digit),
    ("digit_to_letter", op_digit_to_letter),
    ("pair_swap", op_pair_swap),
    ("delete_char", op_delete_char),
    ("duplicate_char", op_duplicate_char),
    ("swap_adjacent", op_swap_adjacent),
    ("split_word", op_split_word),
    ("merge_words", op_merge_words),
    ("truncate_tail", op_truncate_tail),
    ("case_mix", op_case_mix),
    ("dot_noise", op_dot_noise),
]
OPERATOR_BY_NAME = dict(OPERATORS)

# How much damage one line carries. Most OCR lines are only slightly off; a few
# are wrecked.
SEVERITY_WEIGHTS = [0.30, 0.40, 0.22, 0.08]


# --------------------------------------------------------------------------
# Arabic variants
# --------------------------------------------------------------------------

ARABIC_VARIANTS = [("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ى", "ي"), ("ة", "ه"), ("ؤ", "و"), ("ئ", "ي")]


def arabic_variant(text: str, rng: random.Random) -> str:
    """Fold one Arabic letter the way a different keyboard or OCR run would."""
    spots = [(i, ch) for i, ch in enumerate(text) if ch in dict(ARABIC_VARIANTS)]
    if not spots:
        return text
    index, ch = rng.choice(spots)
    return text[:index] + dict(ARABIC_VARIANTS)[ch] + text[index + 1 :]


# --------------------------------------------------------------------------
# one case
# --------------------------------------------------------------------------


def form_tokens(row: dict) -> tuple[str, ...]:
    tokens = FORM_TOKENS.get(row["form_code"])
    if tokens:
        return tokens
    return FORM_TOKENS.get(row["form_family"] or "", ())


def strength_token(row: dict, rng: random.Random) -> str | None:
    """A strength as it would be typed on the line, sometimes with a digit slip."""
    strength = (row["strength_text"] or "").strip()
    if not strength:
        return None
    token = strength.split("+")[0].strip().replace(" ", "")
    if not token:
        return None
    style = rng.random()
    if style < 0.4:
        token = token.lower()
    elif style < 0.6:
        token = token.upper()
    if rng.random() < 0.25:
        digits = [i for i, ch in enumerate(token) if ch in DIGIT_TO_LETTER]
        if digits:
            index = rng.choice(digits)
            token = token[:index] + DIGIT_TO_LETTER[token[index]] + token[index + 1 :]
    return token


def assemble(name: str, row: dict, rng: random.Random) -> tuple[str, list[str]]:
    """Add the rest of a prescription line around a (possibly damaged) name."""
    context: list[str] = []
    head = name

    tokens = form_tokens(row)
    if tokens and rng.random() < 0.8:
        token = rng.choice(tokens)
        if rng.random() < 0.22:
            head = head + token
        else:
            head = head + " " + token
        context.append("form:" + token)

    strength = strength_token(row, rng)
    if strength and rng.random() < 0.55:
        if rng.random() < 0.25:
            head = head + strength
        else:
            head = head + " " + strength
        context.append("strength:" + strength)

    if rng.random() < 0.45:
        dose = rng.choice(DOSES)
        head = head + " " + dose
        context.append("dose:" + dose)

    # No pack count on the line. The database has no pack column at all
    # (pack_text is empty on every row) and holds some products more than once
    # with the same brand, form and strength, so a count on the line could only
    # ask the matcher to tell apart rows the database cannot tell apart.

    if rng.random() < 0.14:
        debris = rng.choice(DEBRIS)
        head = head + " " + debris
        context.append("debris:" + debris)

    return head, context


def case_transform(text: str, rng: random.Random) -> str:
    style = rng.random()
    if style < 0.45:
        return text.upper()
    if style < 0.70:
        return text.title()
    if style < 0.85:
        return text.lower()
    return text


def build_case(row: dict, split: str, index: int, seed: int) -> dict | None:
    rng = random.Random(f"{seed}:{index}")
    use_arabic = bool(row.get("name_ar")) and rng.random() < 0.02

    if use_arabic:
        name = (row["name_ar"] or "").replace("/", " ").strip()
        name = " ".join(name.split())
        if len(name) < 4:
            return None
        damaged = name
        ops = []
        for _ in range(rng.randint(1, 2)):
            new = arabic_variant(damaged, rng)
            if new != damaged:
                damaged = new
                ops.append("arabic_variant")
        if not ops:
            return None
        line = damaged
        if rng.random() < 0.5:
            strength = strength_token(row, rng)
            if strength:
                line = line + " " + strength
        mode = "arabic"
        severity = len(ops)
        context: list[str] = []
    else:
        name = row["name"].strip()
        damaged = name
        ops = []
        severity = rng.choices([1, 2, 3, 4], weights=SEVERITY_WEIGHTS)[0]
        picked = rng.sample([op_name for op_name, _ in OPERATORS], severity)
        for op_name in picked:
            new = OPERATOR_BY_NAME[op_name](damaged, rng)
            if new != damaged:
                damaged = new
                ops.append(op_name)
        if not ops:
            return None
        line, context = assemble(damaged, row, rng)
        mode = "latin"
        severity = len(ops)

    line = case_transform(line, rng)
    line = " ".join(line.split())
    if len(normalize.compact(line)) < 3:
        return None

    return {
        "id": f"{split}-{index:06d}",
        "split": split,
        "source": "synthetic",
        "mode": mode,
        "line": line,
        "ops": ops,
        "context": context,
        "severity": severity,
        "seed": seed,
        "truth": {
            "tier": row["tier"],
            "product_id": row["product_id"],
            "brand": row["name"],
            "brand_key": row["brand_key"],
            "form_code": row["form_code"],
            "form_family": row["form_family"],
            "strength": row["strength_text"],
        },
    }


# --------------------------------------------------------------------------
# writing the set
# --------------------------------------------------------------------------


def generate_split(pool: list[dict], count: int, seed: int, split: str) -> list[dict]:
    rng = random.Random(f"{seed}:pool")
    cases: list[dict] = []
    attempts = 0
    while len(cases) < count:
        block = pool[:]
        rng.shuffle(block)
        for row in block:
            if len(cases) >= count:
                break
            attempts += 1
            case = build_case(row, split, len(cases), seed)
            if case is not None:
                cases.append(case)
    return cases


def write_jsonl_gz(path: str, cases: list[dict]) -> None:
    with gzip.open(path, "wt", encoding="utf-8", compresslevel=9) as handle:
        for case in cases:
            handle.write(json.dumps(case, ensure_ascii=False, sort_keys=True))
            handle.write("\n")


def write_sample_csv(path: str, cases: list[dict], rows: int) -> None:
    """A spread of rows for eyeballing: every severity level, mixed contexts."""
    buckets: dict[int, list[dict]] = {}
    for case in cases:
        buckets.setdefault(case["severity"], []).append(case)
    picked: list[dict] = []
    per_bucket = max(1, rows // max(1, len(buckets)))
    for severity in sorted(buckets):
        picked.extend(buckets[severity][:per_bucket])
    picked = picked[:rows]
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "split", "line", "true_brand", "true_form", "true_strength", "tier", "product_id", "ops", "context", "severity"])
        for case in picked:
            truth = case["truth"]
            writer.writerow(
                [
                    case["id"],
                    case["split"],
                    case["line"],
                    truth["brand"],
                    truth["form_family"],
                    truth["strength"] or "",
                    truth["tier"],
                    truth["product_id"],
                    " ".join(case["ops"]),
                    " ".join(case["context"]),
                    case["severity"],
                ]
            )


def sha256_of(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the OCR-style evaluation set.")
    parser.add_argument("--db", default=DEFAULT_DB, help="medicine database (default: data/roshtaty_medicines.db)")
    parser.add_argument("--out", default=DEFAULT_OUT, help="output folder (default: data/training)")
    parser.add_argument("--total", type=int, default=100000, help="cases in total across both splits (default 100000)")
    parser.add_argument("--heldout", type=int, default=20000, help="cases in the held-out split (default 20000)")
    parser.add_argument("--seed-train", type=int, default=20261213, help="mangling seed for the train split")
    parser.add_argument("--seed-heldout", type=int, default=777001, help="mangling seed for the held-out split")
    parser.add_argument("--csv-rows", type=int, default=300, help="rows in the eyeball CSV (default 300)")
    args = parser.parse_args()

    if args.heldout >= args.total:
        parser.error("--heldout must be smaller than --total")

    pool = load_pool(args.db)
    if not pool:
        parser.error("no usable product names in " + args.db)
    os.makedirs(args.out, exist_ok=True)

    train_count = args.total - args.heldout
    print(f"pool: {len(pool)} of the products have a name a prescription line could carry")
    print(f"building {train_count} train cases (seed {args.seed_train})")
    train = generate_split(pool, train_count, args.seed_train, "train")
    print(f"building {args.heldout} held-out cases (seed {args.seed_heldout})")
    heldout = generate_split(pool, args.heldout, args.seed_heldout, "heldout")

    train_path = os.path.join(args.out, "ocr_eval_train.jsonl.gz")
    heldout_path = os.path.join(args.out, "ocr_eval_heldout.jsonl.gz")
    write_jsonl_gz(train_path, train)
    write_jsonl_gz(heldout_path, heldout)
    write_sample_csv(os.path.join(args.out, "ocr_eval_sample.csv"), heldout, args.csv_rows)

    manifest = {
        "generated_by": "backend/tools/build_ocr_eval_set.py",
        "database": os.path.relpath(os.path.abspath(args.db), REPO_ROOT),
        "database_sha256": sha256_of(args.db),
        "pool_products": len(pool),
        "products_in_database": count_products(args.db),
        "total_cases": len(train) + len(heldout),
        "train_cases": len(train),
        "heldout_cases": len(heldout),
        "seed_train": args.seed_train,
        "seed_heldout": args.seed_heldout,
        "python": platform.python_version(),
        "files": {
            "train": os.path.basename(train_path),
            "heldout": os.path.basename(heldout_path),
            "sample": "ocr_eval_sample.csv",
        },
    }
    with open(os.path.join(args.out, "manifest.json"), "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2, sort_keys=True)
        handle.write("\n")

    print(f"train   {len(train):>7} cases -> {train_path}")
    print(f"heldout {len(heldout):>7} cases -> {heldout_path}")
    print(f"sample  {min(args.csv_rows, len(heldout)):>7} rows  -> {os.path.join(args.out, 'ocr_eval_sample.csv')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
