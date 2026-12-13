"""Compare what the pipeline answered with what was printed on the page.

The pipeline is called through the app's own HTTP routes, so what arrives here
is exactly what the browser receives: the OCR text, the medicine list, and the
interaction cards. This module turns that into the numbers the benchmark
prints, and it is the only place that decides what counts as correct.

Four things are counted, and they are defined once, here:

    lines detected   OCR lines the line filter labelled "medicine"
    lines resolved   of those, the ones the matcher gave a product to
    correct product  the product on the page, as the database records it
    wrong product    a product that is not the one printed on that line

and for the interaction check:

    duplicate finding  a second card for the same rule and the same products
    false conflict     a card the medicines printed on the page do not support

A card that repeats a true one is counted as a duplicate, not also as a false
conflict, so the two columns never count the same card twice.
"""

from __future__ import annotations

import os
import re
import sqlite3
import sys

EVAL_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(EVAL_DIR)
BACKEND_DIR = os.path.join(REPO_ROOT, "backend")
DEFAULT_DB = os.path.join(REPO_ROOT, "data", "roshtaty_medicines.db")

if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from services.rx import normalize  # noqa: E402

LABEL_RULES = ("label_avoid", "label_caution")
SYSTEMIC_ANTIBIOTIC_CLASSES = {"antibiotic", "antibiotic/antiprotozoal"}


# ---------------------------------------------------------------------------
# The database facts the judgement needs
# ---------------------------------------------------------------------------


class Truth:
    """Ingredient and label-pair facts, read once from the medicine database."""

    def __init__(self, db_path: str = DEFAULT_DB):
        connection = sqlite3.connect("file:" + os.path.abspath(db_path) + "?mode=ro", uri=True)
        connection.row_factory = sqlite3.Row
        self.ingredients: dict[tuple[str, int], dict[int, str]] = {}
        self.drug_classes: dict[int, str] = {}
        for row in connection.execute(
            """
            SELECT 'community' AS tier, mi.medicine_id AS product_id,
                   i.id AS ingredient_id, i.drug_class AS drug_class
            FROM rx_medicine_ingredients mi
            JOIN rx_ingredients i ON i.id = mi.ingredient_id
            """
        ):
            self.ingredients.setdefault((row["tier"], row["product_id"]), {})[
                row["ingredient_id"]
            ] = (row["drug_class"] or "").strip()
            self.drug_classes[row["ingredient_id"]] = (row["drug_class"] or "").strip()

        self.avoid: set[tuple[int, int]] = set()
        self.caution: set[tuple[int, int]] = set()
        for table, target in (("rx_pairs_avoid", self.avoid), ("rx_pairs_caution", self.caution)):
            for row in connection.execute(
                f"SELECT label_ingredient_id, named_ingredient_id FROM {table}"
            ):
                target.add(pair_key(row["label_ingredient_id"], row["named_ingredient_id"]))
        connection.close()

    def ingredient_ids(self, product: tuple[str, int]) -> set[int]:
        return set(self.ingredients.get(product, {}))

    def is_antibiotic(self, ingredient_id: int) -> bool:
        return self.drug_classes.get(ingredient_id, "").lower() in SYSTEMIC_ANTIBIOTIC_CLASSES


def pair_key(a: int, b: int) -> tuple[int, int]:
    return (a, b) if a <= b else (b, a)


# ---------------------------------------------------------------------------
# One medicine line
# ---------------------------------------------------------------------------


def brand_key(name: str | None) -> str:
    """The name as the matcher compares it: folded name tokens."""
    return " ".join(normalize.name_tokens(name or ""))


def norm_strength(value: str | None) -> str:
    """'500 mg' and '500MG' are the same strength written two ways."""
    return re.sub(r"\s+", "", (value or "")).upper()


def norm_form(code_or_name: str | None) -> str | None:
    """'Capsule', 'CAPSULE' and the form code 'capsule' are the same form."""
    if not code_or_name:
        return None
    key = str(code_or_name).strip().lower()
    return normalize.form_family(key) or key


def strengths_named(text: str | None) -> set[str]:
    """Every strength a piece of text names, in one written form."""
    found = {norm_strength(value) for value in normalize.strengths(text or "")}
    if text:
        whole = norm_strength(text)
        if re.fullmatch(r"\d+(?:[.,]\d+)?(?:MG|ML|MCG|GM|G|IU|%)", whole):
            found.add(whole)
    return found


def product_matches(predicted: dict, truth_item: dict) -> tuple[bool, str]:
    """Is this answer the product the line was printed from?

    Same brand and same dosage form, and the strength the page named. When the
    page did not name a strength, or named an unclear one, any row of that
    brand and form is the right answer.
    """
    predicted_brand = brand_key(predicted.get("brand_name"))
    truth_brand = truth_item["brand_key"]
    if predicted_brand != truth_brand:
        short, long = sorted((predicted_brand, truth_brand), key=len)
        near = bool(short) and (short in long or (len(short) >= 4 and short[:4] == long[:4]))
        return False, "near_miss_brand" if near else "wrong_drug"

    predicted_form = norm_form(predicted.get("dosage_form") or predicted.get("dosage_form_code"))
    if truth_item.get("form_family") and predicted_form != truth_item["form_family"]:
        return False, "wrong_form"

    if truth_item.get("strength") and not truth_item.get("strength_unclear"):
        # The strength can sit in its own column or inside the product name
        # ("Nerhasilda 25 mg" with an empty strength column), so both are read.
        wanted = strengths_named(truth_item["strength"]) | strengths_named(truth_item.get("brand_name"))
        found = strengths_named(predicted.get("strength")) | strengths_named(predicted.get("brand_name"))
        if wanted and not (wanted & found):
            return False, "wrong_strength"
    return True, ""


# ---------------------------------------------------------------------------
# What the page should have produced
# ---------------------------------------------------------------------------


def expected_conflicts(items: list[dict], truth: Truth) -> set[tuple[str, frozenset]]:
    """Every interaction card this page should produce, as (rule, products)."""
    expected: set[tuple[str, frozenset]] = set()
    keys = [(item["tier"], item["product_id"]) for item in items]
    for first in range(len(items)):
        for second in range(first + 1, len(items)):
            left, right = keys[first], keys[second]
            if left == right:
                continue
            left_ingredients = truth.ingredient_ids(left)
            right_ingredients = truth.ingredient_ids(right)
            products = frozenset((left, right))
            if left_ingredients & right_ingredients:
                expected.add(("same_ingredient", products))
            for a in left_ingredients:
                for b in right_ingredients:
                    if a == b:
                        continue
                    key = pair_key(a, b)
                    if key in truth.avoid:
                        expected.add(("label_avoid", products))
                    elif key in truth.caution:
                        expected.add(("label_caution", products))

    antibiotics = [
        key for key in keys
        if any(truth.is_antibiotic(i) for i in truth.ingredient_ids(key))
    ]
    if len(set(antibiotics)) >= 2:
        expected.add(("two_antibiotics", frozenset(set(antibiotics))))
    return expected


def finding_key(finding: dict) -> tuple[str, frozenset]:
    products = frozenset(
        (medicine.get("tier") or "community", medicine.get("product_id"))
        for medicine in finding.get("medicines") or []
        if medicine.get("product_id") is not None
    )
    return (finding.get("rule") or "", products)


def finding_supported(finding: dict, items: list[dict], truth: Truth,
                      expected: set[tuple[str, frozenset]]) -> bool:
    """Is this card backed by the medicines actually printed on the page?"""
    rule, products = finding_key(finding)
    if not products:
        return False
    if (rule, products) in expected:
        return True

    printed = {(item["tier"], item["product_id"]) for item in items}
    if not products <= printed:
        return False
    if rule == "same_ingredient":
        shared = None
        for product in products:
            ingredients = truth.ingredient_ids(product)
            shared = ingredients if shared is None else (shared & ingredients)
        return bool(shared)
    if rule == "two_antibiotics":
        return all(
            any(truth.is_antibiotic(i) for i in truth.ingredient_ids(product))
            for product in products
        )
    return False


# ---------------------------------------------------------------------------
# One image
# ---------------------------------------------------------------------------


def judge_image(entry: dict, extracted: dict, analysis: dict, truth: Truth) -> dict:
    """Score one page: the medicine lines and the interaction cards."""
    items = entry["items"]
    lines = analysis.get("lines") or []
    medicines = analysis.get("medicines") or []

    detected = sum(1 for line in lines if line.get("kind") == "medicine")
    resolved = [medicine for medicine in medicines if medicine.get("product_id") is not None]

    claimed: set[int] = set()
    results: list[dict] = []
    for medicine in resolved:
        match = None
        for index, item in enumerate(items):
            if index in claimed:
                continue
            ok, reason = product_matches(medicine, item)
            if ok:
                match = (index, reason)
                break
        if match is not None:
            claimed.add(match[0])
            results.append({"medicine": medicine, "truth": items[match[0]],
                            "correct": True, "failure": ""})
        else:
            nearest = nearest_unclaimed(medicine, items, claimed)
            results.append({"medicine": medicine, "truth": nearest,
                            "correct": False,
                            "failure": failure_reason(medicine, nearest)})

    findings = analysis.get("interactions") or []
    expected = expected_conflicts(items, truth)
    seen: set[tuple[str, frozenset]] = set()
    duplicates = 0
    false_conflicts = 0
    true_conflicts = 0
    unsupported: list[dict] = []
    for finding in findings:
        key = finding_key(finding)
        if key in seen:
            duplicates += 1
            continue
        seen.add(key)
        if finding_supported(finding, items, truth, expected):
            true_conflicts += 1
        else:
            false_conflicts += 1
            unsupported.append(finding)

    return {
        "id": entry["id"],
        "format": entry["format"],
        "variant": entry["variant"],
        "font_family": entry["font_family"],
        "font_style": entry["font_style"],
        "script": entry["script"],
        "items": len(items),
        "detected": detected,
        "resolved": len(resolved),
        "correct": sum(1 for result in results if result["correct"]),
        "wrong": sum(1 for result in results if not result["correct"]),
        "missed": len(items) - len(claimed),
        "extra": max(0, detected - len(items)),
        "missed_items": [item["rendered_text"] for index, item in enumerate(items)
                         if index not in claimed],
        "conflict_cards": len(findings),
        "true_conflicts": true_conflicts,
        "false_conflicts": false_conflicts,
        "duplicates": duplicates,
        "expected_conflicts": len(expected),
        "ocr_confidence": extracted.get("confidence"),
        "ocr_words": extracted.get("word_count"),
        "seconds": None,
        "error": None,
        "raw_text": extracted.get("raw_text") or "",
        "lines": results,
        "unsupported_findings": [
            {"rule": finding.get("rule"), "title": finding.get("title")} for finding in unsupported
        ],
    }


def nearest_unclaimed(medicine: dict, items: list[dict], claimed: set[int]) -> dict | None:
    """The printed line this wrong answer was probably meant to be."""
    position = medicine.get("line_index")
    candidates = [index for index in range(len(items)) if index not in claimed]
    if not candidates:
        return None
    if position is None:
        return items[candidates[0]]
    return items[min(candidates, key=lambda index: abs(index - position))]


def failure_reason(medicine: dict, truth_item: dict | None) -> str:
    if truth_item is None:
        return "extra_line"
    ok, reason = product_matches(medicine, truth_item)
    return "" if ok else reason


# ---------------------------------------------------------------------------
# The table
# ---------------------------------------------------------------------------

COLUMNS = (
    "images",
    "detected",
    "resolved",
    "correct",
    "wrong",
    "duplicates",
    "false_conflicts",
    "seconds",
)

HEADINGS = (
    "images",
    "lines detected",
    "lines resolved",
    "correct product",
    "wrong product",
    "duplicate findings",
    "false conflicts",
    "s/image",
)


def aggregate(rows: list[dict]) -> dict:
    """Add up one group of images."""
    total = {
        "images": len(rows),
        "detected": sum(row["detected"] for row in rows),
        "resolved": sum(row["resolved"] for row in rows),
        "correct": sum(row["correct"] for row in rows),
        "wrong": sum(row["wrong"] for row in rows),
        "duplicates": sum(row["duplicates"] for row in rows),
        "false_conflicts": sum(row["false_conflicts"] for row in rows),
        "true_conflicts": sum(row["true_conflicts"] for row in rows),
        "conflict_cards": sum(row["conflict_cards"] for row in rows),
        "expected_conflicts": sum(row["expected_conflicts"] for row in rows),
        "items": sum(row["items"] for row in rows),
        "missed": sum(row["missed"] for row in rows),
        "extra": sum(row.get("extra") or 0 for row in rows),
        "errors": sum(1 for row in rows if row["error"]),
    }
    seconds = [row["seconds"] for row in rows if row["seconds"] is not None]
    total["seconds"] = round(sum(seconds) / len(seconds), 2) if seconds else 0.0
    total["total_seconds"] = round(sum(seconds), 1)
    total["correct_rate"] = (
        round(100.0 * total["correct"] / total["resolved"], 1) if total["resolved"] else 0.0
    )
    total["resolution_rate"] = (
        round(100.0 * total["resolved"] / total["detected"], 1) if total["detected"] else 0.0
    )
    total["line_recall"] = (
        round(100.0 * total["correct"] / total["items"], 1) if total["items"] else 0.0
    )
    return total


def group_by(rows: list[dict], key: str) -> dict[str, dict]:
    groups: dict[str, list[dict]] = {}
    for row in rows:
        groups.setdefault(row[key], []).append(row)
    return {name: aggregate(group) for name, group in groups.items()}


def format_table(title: str, groups: dict[str, dict], order: list[str] | None = None) -> str:
    """One table, fixed column widths, no rounding of counts."""
    names = [name for name in (order or []) if name in groups]
    names += sorted(name for name in groups if name not in names)
    widths = [max(len(HEADINGS[index]), 6) for index in range(len(HEADINGS))]
    width_name = max([len(title)] + [len(name) for name in names] + [6])

    lines = [f"{title:<{width_name}}  " + "  ".join(
        f"{HEADINGS[index]:>{widths[index]}}" for index in range(len(HEADINGS))
    )]
    lines.append("-" * len(lines[0]))
    for name in names:
        stats = groups[name]
        cells = [
            f"{stats['images']:>{widths[0]}}",
            f"{stats['detected']:>{widths[1]}}",
            f"{stats['resolved']:>{widths[2]}}",
            f"{stats['correct']:>{widths[3]}}",
            f"{stats['wrong']:>{widths[4]}}",
            f"{stats['duplicates']:>{widths[5]}}",
            f"{stats['false_conflicts']:>{widths[6]}}",
            f"{stats['seconds']:>{widths[7]}.2f}",
        ]
        lines.append(f"{name:<{width_name}}  " + "  ".join(cells))
    return "\n".join(lines)


def worst_cases(rows: list[dict], count: int = 5) -> list[dict]:
    """The pages that went worst, by wrong answers first, then missed lines."""

    def severity(row: dict) -> tuple:
        return (
            -row["wrong"],
            -row["missed"],
            -row["false_conflicts"],
            row["correct"],
            row["id"],
        )

    return sorted(rows, key=severity)[:count]


def explain(row: dict) -> str:
    """A short, concrete account of what went wrong on one page."""
    parts: list[str] = []
    failures: dict[str, int] = {}
    for line in row["lines"]:
        if line["correct"]:
            continue
        name = line["failure"] or "unmatched"
        failures[name] = failures.get(name, 0) + 1
    if row["missed"]:
        parts.append(f"{row['missed']} of {row['items']} printed lines were not answered correctly")
    if failures:
        detail = ", ".join(f"{name} x{count}" for name, count in sorted(failures.items()))
        parts.append(f"wrong answers: {detail}")
    if row.get("extra"):
        parts.append(f"{row['extra']} extra line(s) called a medicine that are not on the prescription")
    if row["false_conflicts"]:
        parts.append(f"{row['false_conflicts']} conflict card(s) the page does not support")
    if row["duplicates"]:
        parts.append(f"{row['duplicates']} duplicate card(s)")
    if row["error"]:
        parts.append(f"request failed: {row['error']}")
    return "; ".join(parts) if parts else "no failure recorded"


def detail_lines(row: dict, limit: int = 6) -> list[str]:
    """The evidence for one page: what OCR saw, what was answered, what was missed."""
    lines: list[str] = []
    for line in row["lines"]:
        if line["correct"]:
            continue
        medicine = line["medicine"]
        answer = " ".join(part for part in (medicine.get("brand_name"),
                                            medicine.get("strength")) if part)
        lines.append(
            f"      wrong  OCR read {line['medicine'].get('raw_line', '').strip()!r}"
            f"  ->  {answer}  [{line['failure'] or 'unmatched'}]"
        )
        if len(lines) >= limit:
            break
    for text in (row.get("missed_items") or [])[: max(0, limit - len(lines))]:
        lines.append(f"      missed printed line: {text}")
    return lines
