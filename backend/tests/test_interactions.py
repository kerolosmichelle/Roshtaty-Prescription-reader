"""Step 3 tests: conflicts between the medicines picked for one prescription."""

import os
import sys
import unittest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from services.rx.fuzzy_match import get_index  # noqa: E402
from services.rx.interactions import get_engine  # noqa: E402

INDEX = get_index()
ENGINE = get_engine()


def pick(line):
    return {"raw_line": line, "candidate": INDEX.match_line(line)["candidate"]}


def check(*lines):
    return ENGINE.check([pick(line) for line in lines])


def rules(result):
    return [finding["rule"] for finding in result["findings"]]


class LabelPairs(unittest.TestCase):
    def test_contraindication_pair_is_flagged(self):
        result = check("Brufen 400mg tab", "Aggrex 75mg tab")
        self.assertIn("label_avoid", rules(result))

    def test_contraindication_carries_its_label_evidence(self):
        finding = next(
            item for item in check("Brufen 400mg tab", "Aggrex 75mg tab")["findings"]
            if item["rule"] == "label_avoid"
        )
        evidence = finding["evidence"]
        self.assertTrue(evidence["label_quote"])
        self.assertEqual(evidence["label_section"], "contraindications")
        self.assertTrue(evidence["source_url"].startswith("https://"))
        self.assertTrue(evidence["retrieved_date"])

    def test_pair_order_does_not_matter(self):
        forward = check("Brufen 400mg tab", "Aggrex 75mg tab")
        backward = check("Aggrex 75mg tab", "Brufen 400mg tab")
        self.assertEqual(rules(forward), rules(backward))

    def test_caution_pair_is_flagged(self):
        result = check("Zithromax tab 500mg", "Coumadin 5mg tab")
        self.assertIn("label_caution", rules(result))
        finding = next(item for item in result["findings"] if item["rule"] == "label_caution")
        self.assertEqual(finding["severity"], "medium")
        self.assertEqual(finding["evidence"]["label_section"], "drug_interactions")

    def test_context_flag_is_kept_with_the_finding(self):
        finding = next(
            item for item in check("Brufen 400mg tab", "Aggrex 75mg tab")["findings"]
            if item["rule"] == "label_avoid"
        )
        self.assertTrue(finding["evidence"]["context_flag"])
        self.assertEqual(finding["severity"], "medium")


class OneFindingPerIngredientPair(unittest.TestCase):
    """A drug written on two lines is one conflict, not two cards.

    "Ciproxin" and "Ciprofloxacin" are two product rows that both carry
    ciprofloxacin. Paired with tizanidine they used to produce the same
    "Label interaction: Ciprofloxacin with Tizanidine" card twice, so the panel
    counted four conflicts for a prescription with two real ones.
    """

    LINES = ("Ciproxin 500mg tab", "Ciprofloxacin 500mg tab", "Tizanidine 2mg tab")

    def test_the_same_pair_from_two_product_rows_is_one_finding(self):
        result = check(*self.LINES)
        cautions = [finding for finding in result["findings"] if finding["rule"] == "label_caution"]
        self.assertEqual(len(cautions), 1, [finding["title"] for finding in cautions])
        self.assertEqual(cautions[0]["title"], "Label interaction: Ciprofloxacin with Tizanidine")

    def test_the_one_finding_keeps_every_product_that_carries_the_pair(self):
        finding = next(
            item for item in check(*self.LINES)["findings"] if item["rule"] == "label_caution"
        )
        brands = [medicine["brand_name"] for medicine in finding["medicines"]]
        self.assertEqual(len(brands), 3, brands)
        self.assertEqual(len(set(brands)), 3, brands)

    def test_no_two_findings_share_a_rule_and_an_ingredient_pair(self):
        result = check(*self.LINES, "Brufen 400mg tab", "Aggrex 75mg tab")
        keys = [
            (finding["rule"], tuple(sorted(finding["ingredients"])))
            for finding in result["findings"]
        ]
        self.assertEqual(len(keys), len(set(keys)), keys)


class TwoAntibiotics(unittest.TestCase):
    def test_two_antibiotics_are_flagged(self):
        result = check("Zithromax tab 500mg", "Augmentin 1gm tab")
        self.assertIn("two_antibiotics", rules(result))

    def test_two_antibiotics_finding_names_both(self):
        finding = next(
            item for item in check("Zithromax tab 500mg", "Augmentin 1gm tab")["findings"]
            if item["rule"] == "two_antibiotics"
        )
        self.assertEqual(finding["severity"], "high")
        brands = " ".join(medicine["brand_name"] for medicine in finding["medicines"])
        self.assertIn("Zithromax", brands)
        self.assertIn("Augmentin", brands)
        self.assertIn("Azithromycin", finding["ingredients"])

    def test_one_antibiotic_alone_is_not_flagged(self):
        result = check("Zithromax tab 500mg", "Betaderm Cream")
        self.assertNotIn("two_antibiotics", rules(result))

    def test_unrelated_medicines_have_no_findings(self):
        self.assertEqual(check("Betaderm Cream", "Brufen 400mg tab")["findings"], [])


class StructuralChecks(unittest.TestCase):
    def test_same_ingredient_twice_is_flagged(self):
        result = check("Brufen 400mg tab", "Alphafen 600mg tab")
        self.assertIn("same_ingredient", rules(result))

    def test_product_without_composition_is_reported_as_unchecked(self):
        result = check("Congestal tab", "Betaderm Cream")
        unchecked = [item["brand_name"] for item in result["unchecked"]]
        self.assertIn("CONGESTAL", unchecked)
        for item in result["unchecked"]:
            self.assertIn("no ingredient list", item["reason"])

    def test_every_finding_is_review_only(self):
        for finding in check("Brufen 400mg tab", "Aggrex 75mg tab", "Coumadin 5mg tab")["findings"]:
            self.assertTrue(finding["review_only"])

    def test_findings_are_not_duplicated(self):
        result = check("Brufen 400mg tab", "Aggrex 75mg tab", "Coumadin 5mg tab")
        keys = [
            (finding["rule"], tuple(sorted(item["product_id"] for item in finding["medicines"])))
            for finding in result["findings"]
        ]
        self.assertEqual(len(keys), len(set(keys)))

    def test_disclaimer_is_returned(self):
        self.assertIn("not a prescribing authority", check("Brufen 400mg tab")["disclaimer"])

    def test_pair_tables_are_loaded(self):
        counts = ENGINE.pair_counts()
        self.assertEqual(counts["avoid"], 13)
        self.assertGreater(counts["caution"], 100)


if __name__ == "__main__":
    unittest.main()
