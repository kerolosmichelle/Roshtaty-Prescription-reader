"""The counting has to be right before any number from it is worth reading.

These tests feed the judge invented pipeline answers. No OCR, no images, no
app: just what a correct answer, a wrong one, a duplicated card and an
unsupported card each have to count as.
"""

import os
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVAL_DIR = os.path.join(REPO_ROOT, "evals")
BACKEND_DIR = os.path.join(REPO_ROOT, "backend")
for path in (EVAL_DIR, BACKEND_DIR):
    if path not in sys.path:
        sys.path.insert(0, path)

import judge  # noqa: E402


def item(position, brand, strength, form, product_id=None, unclear=False):
    return {
        "item_id": f"i{position}",
        "rendered_text": f"{brand} {strength or ''} {form}".strip(),
        "language": "latin",
        "tier": "community",
        "product_id": product_id if product_id is not None else 1000 + position,
        "brand_name": brand,
        "brand_key": judge.brand_key(brand),
        "form_code": form,
        "form_family": form,
        "strength": strength,
        "strength_unclear": unclear,
        "repeat_of": None,
        "scribbled": False,
    }


def medicine(raw, brand, strength=None, form="tablet", product_id=1, line_index=0):
    return {
        "line_index": line_index,
        "raw_line": raw,
        "brand_name": brand,
        "strength": strength,
        "dosage_form": form,
        "product_id": product_id,
        "tier": "community",
        "band": "high",
        "confidence": 0.9,
    }


class OneLineIsJudged(unittest.TestCase):
    def test_the_same_product_is_correct(self):
        printed = item(0, "Augmentin", "625MG", "tablet")
        ok, reason = judge.product_matches(
            {"brand_name": "Augmentin", "strength": "625MG", "dosage_form": "Tablet"}, printed)
        self.assertTrue(ok, reason)

    def test_a_strength_inside_the_name_still_counts(self):
        printed = item(0, "Nerhasilda", "25MG", "tablet")
        ok, reason = judge.product_matches(
            {"brand_name": "Nerhasilda 25 mg", "strength": None, "dosage_form": "Tablet"}, printed)
        self.assertTrue(ok, reason)

    def test_another_strength_is_wrong(self):
        printed = item(0, "Augmentin", "625MG", "tablet")
        ok, reason = judge.product_matches(
            {"brand_name": "Augmentin", "strength": "1GM", "dosage_form": "Tablet"}, printed)
        self.assertFalse(ok)
        self.assertEqual(reason, "wrong_strength")

    def test_an_unclear_strength_accepts_any_row(self):
        printed = item(0, "Augmentin", "625MG", "tablet", unclear=True)
        ok, _ = judge.product_matches(
            {"brand_name": "Augmentin", "strength": "1GM", "dosage_form": "Tablet"}, printed)
        self.assertTrue(ok)

    def test_another_form_is_wrong(self):
        printed = item(0, "Ventolin", None, "inhaler")
        ok, reason = judge.product_matches(
            {"brand_name": "Ventolin", "strength": None, "dosage_form": "Tablet"}, printed)
        self.assertFalse(ok)
        self.assertEqual(reason, "wrong_form")

    def test_another_drug_is_wrong(self):
        printed = item(0, "Augmentin", "625MG", "tablet")
        ok, reason = judge.product_matches(
            {"brand_name": "Panadol", "strength": "500MG", "dosage_form": "Tablet"}, printed)
        self.assertFalse(ok)
        self.assertEqual(reason, "wrong_drug")


class OnePageIsCounted(unittest.TestCase):
    def setUp(self):
        self.truth = judge.Truth()
        self.entry = {
            "id": "page",
            "format": "plain_paper",
            "variant": "en_sans",
            "font_family": "Open Sans",
            "font_style": "sans",
            "script": "latin",
            "items": [
                item(0, "Augmentin", "625MG", "tablet", product_id=431),
                item(1, "Panadol Advance", "500MG", "tablet", product_id=42),
            ],
        }
        self.extracted = {"raw_text": "text", "confidence": 91.0, "word_count": 20}

    def analysis(self, medicines, findings=(), lines=None):
        return {
            "lines": lines if lines is not None else [
                {"index": index, "raw": medicine["raw_line"], "kind": "medicine"}
                for index, medicine in enumerate(medicines)
            ],
            "medicines": medicines,
            "interactions": list(findings),
        }

    def test_two_right_answers_are_two_correct(self):
        analysis = self.analysis([
            medicine("Augmentin 625MG tab", "Augmentin", "625MG", "Tablet", 431, 0),
            medicine("Panadol 500MG tab", "Panadol Advance", "500MG", "Tablet", 42, 1),
        ])
        row = judge.judge_image(self.entry, self.extracted, analysis, self.truth)
        self.assertEqual((row["detected"], row["resolved"], row["correct"], row["wrong"]), (2, 2, 2, 0))
        self.assertEqual(row["missed"], 0)

    def test_a_wrong_answer_and_a_missing_line_are_counted_apart(self):
        analysis = self.analysis([
            medicine("Augmentin 1GM tab", "Augmentin", "1GM", "Tablet", 431, 0),
        ])
        row = judge.judge_image(self.entry, self.extracted, analysis, self.truth)
        self.assertEqual((row["detected"], row["resolved"], row["correct"], row["wrong"]), (1, 1, 0, 1))
        self.assertEqual(row["missed"], 2)
        self.assertEqual(row["lines"][0]["failure"], "wrong_strength")

    def test_a_letterhead_line_called_a_medicine_shows_up(self):
        analysis = self.analysis(
            [medicine("Augmentin 625MG tab", "Augmentin", "625MG", "Tablet", 431, 0)],
            lines=[
                {"index": 0, "raw": "Dr. Hala Mostafa, MD", "kind": "medicine"},
                {"index": 1, "raw": "Augmentin 625MG tab", "kind": "medicine"},
                {"index": 2, "raw": "Date: 12 Oct 2026", "kind": "date"},
            ],
        )
        analysis["medicines"] = [
            medicine("Dr. Hala Mostafa, MD", "Halo", None, "Tablet", 9, 0),
            medicine("Augmentin 625MG tab", "Augmentin", "625MG", "Tablet", 431, 1),
        ]
        row = judge.judge_image(self.entry, self.extracted, analysis, self.truth)
        self.assertEqual(row["detected"], 2)
        self.assertEqual(row["correct"], 1)
        self.assertEqual(row["wrong"], 1)
        self.assertEqual(row["extra"], 0)

    def test_a_repeated_card_is_a_duplicate_not_a_false_conflict(self):
        pair = next(iter(sorted(self.truth.caution)))
        printed = [
            product for product, ingredients in sorted(self.truth.ingredients.items())
            if pair[0] in ingredients
        ][:1] + [
            product for product, ingredients in sorted(self.truth.ingredients.items())
            if pair[1] in ingredients
        ][:1]
        self.assertEqual(len(printed), 2)
        card = {
            "rule": "label_caution",
            "medicines": [{"tier": tier, "product_id": product} for tier, product in printed],
        }
        entry = dict(self.entry, items=[
            item(0, "left", None, "tablet", product_id=printed[0][1]),
            item(1, "right", None, "tablet", product_id=printed[1][1]),
        ])
        analysis = self.analysis([], findings=[card, dict(card)])
        row = judge.judge_image(entry, self.extracted, analysis, self.truth)
        self.assertEqual(row["conflict_cards"], 2)
        self.assertEqual(row["duplicates"], 1)
        self.assertEqual(row["false_conflicts"], 0)
        self.assertEqual(row["true_conflicts"], 1)

    def test_a_card_the_page_does_not_support_is_a_false_conflict(self):
        card = {
            "rule": "label_caution",
            "medicines": [{"tier": "community", "product_id": 5},
                          {"tier": "community", "product_id": 6}],
        }
        analysis = self.analysis([], findings=[card])
        row = judge.judge_image(self.entry, self.extracted, analysis, self.truth)
        self.assertEqual(row["false_conflicts"], 1)
        self.assertEqual(row["true_conflicts"], 0)
        self.assertEqual(row["duplicates"], 0)


class TheTableAddsUp(unittest.TestCase):
    def rows(self):
        return [
            {"id": "a", "format": "plain_paper", "font_family": "Open Sans", "items": 4,
             "detected": 5, "resolved": 4, "correct": 3, "wrong": 1, "missed": 1,
             "duplicates": 0, "false_conflicts": 1, "true_conflicts": 1,
             "conflict_cards": 2, "expected_conflicts": 2, "extra": 1, "seconds": 2.0,
             "error": None, "lines": [], "unsupported_findings": []},
            {"id": "b", "format": "clinic_pad", "font_family": "Caveat", "items": 3,
             "detected": 3, "resolved": 3, "correct": 1, "wrong": 2, "missed": 2,
             "duplicates": 1, "false_conflicts": 0, "true_conflicts": 1,
             "conflict_cards": 2, "expected_conflicts": 1, "extra": 0, "seconds": 4.0,
             "error": None, "lines": [], "unsupported_findings": []},
        ]

    def test_totals_are_sums(self):
        total = judge.aggregate(self.rows())
        self.assertEqual(total["images"], 2)
        self.assertEqual(total["detected"], 8)
        self.assertEqual(total["correct"], 4)
        self.assertEqual(total["wrong"], 3)
        self.assertEqual(total["duplicates"], 1)
        self.assertEqual(total["false_conflicts"], 1)
        self.assertEqual(total["seconds"], 3.0)

    def test_correct_never_exceeds_the_printed_lines(self):
        total = judge.aggregate(self.rows())
        self.assertLessEqual(total["correct"], total["items"])
        self.assertEqual(total["correct"] + total["wrong"], total["resolved"])

    def test_the_table_prints_the_columns_that_were_asked_for(self):
        table = judge.format_table("by format", judge.group_by(self.rows(), "format"))
        for heading in ("images", "lines detected", "lines resolved", "correct product",
                        "wrong product", "duplicate findings", "false conflicts", "s/image"):
            self.assertIn(heading, table)
        self.assertIn("plain_paper", table)

    def test_the_worst_pages_come_first(self):
        worst = judge.worst_cases(self.rows(), 2)
        self.assertEqual(worst[0]["id"], "b")


if __name__ == "__main__":
    unittest.main()
