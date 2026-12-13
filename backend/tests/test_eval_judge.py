"""The evaluation judge: what counts as the right row, and what does not.

The judge reads the row a line was built from, never the matcher's own
confidence, so a matcher change cannot move the number by itself.
"""

import os
import sys
import unittest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)
if os.path.join(BACKEND_DIR, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(BACKEND_DIR, "tools"))

import evaluate_matcher as evaluation  # noqa: E402


def case(line, brand="Aspocid", brand_key="ASPOCID", form="tablet", strength="75MG"):
    return {
        "id": "case-1",
        "line": line,
        "ops": [],
        "context": [],
        "severity": 1,
        "mode": "latin",
        "truth": {
            "tier": "community",
            "product_id": 10,
            "brand": brand,
            "brand_key": brand_key,
            "form_family": form,
            "strength": strength,
        },
    }


def pick(brand="Aspocid", form="tablet", strength="75MG", product_id=10, tier="community"):
    return {
        "candidate": {
            "tier": tier,
            "product_id": product_id,
            "brand_name": brand,
            "dosage_form": form.title(),
            "dosage_form_code": form,
            "strength": strength,
            "score": 0.99,
            "confidence": 0.99,
            "band": "high",
        },
        "needs_review": False,
    }


class ExactRow(unittest.TestCase):
    def test_the_same_row_is_exact(self):
        verdict = evaluation.judge(case("Aspocid 75mg tab"), pick())
        self.assertTrue(verdict["exact_row"])
        self.assertTrue(verdict["right_product"])

    def test_an_identical_duplicate_row_counts_as_exact(self):
        # The database holds the same brand, form and strength more than once
        # and has no pack data, so either row is the same row to a pharmacist.
        verdict = evaluation.judge(case("Aspocid 75mg tab"), pick(product_id=99))
        self.assertTrue(verdict["exact_row"])

    def test_a_different_strength_is_not_exact(self):
        verdict = evaluation.judge(
            case("Aspocid 150mg tab", strength="150MG"), pick(strength="75MG", product_id=99)
        )
        self.assertFalse(verdict["exact_row"])
        self.assertFalse(verdict["right_product"])
        self.assertEqual(verdict["failure"], "wrong_strength")

    def test_a_different_form_is_not_exact(self):
        verdict = evaluation.judge(case("Aspocid 75mg syrup"), pick(form="syrup", product_id=99))
        self.assertFalse(verdict["exact_row"])


class CompoundStrength(unittest.TestCase):
    def test_the_amount_on_the_line_matches_the_concentration(self):
        verdict = evaluation.judge(
            case("Cetal 125mg syrup", brand="Cetal", brand_key="CETAL", form="syrup", strength="125MG/5ML"),
            pick(brand="Cetal", form="syrup", strength="125MG/5ML"),
        )
        self.assertTrue(verdict["right_product"])
        self.assertTrue(verdict["exact_row"])

    def test_a_line_that_names_no_strength_is_not_judged_on_one(self):
        verdict = evaluation.judge(
            case("Cetal syrup", brand="Cetal", brand_key="CETAL", form="syrup", strength="125MG/5ML"),
            pick(brand="Cetal", form="syrup", strength="125MG/5ML"),
        )
        self.assertTrue(verdict["right_product"])

    def test_the_wrong_concentration_is_wrong(self):
        verdict = evaluation.judge(
            case("Cetal 500mg syrup", brand="Cetal", brand_key="CETAL", form="syrup", strength="125MG/5ML"),
            pick(brand="Cetal", form="syrup", strength="125MG/5ML"),
        )
        self.assertFalse(verdict["right_product"])


if __name__ == "__main__":
    unittest.main()
