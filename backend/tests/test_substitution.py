"""Step 4 tests: alternatives that clear the rest, offered for review only."""

import os
import sys
import unittest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from services.rx.fuzzy_match import get_index  # noqa: E402
from services.rx.interactions import get_engine  # noqa: E402
from services.rx.substitution import get_substitution  # noqa: E402

INDEX = get_index()
ENGINE = get_engine()
SUBSTITUTION = get_substitution(INDEX)


def pick(line):
    return {"raw_line": line, "candidate": INDEX.match_line(line)["candidate"]}


def analyse(*lines):
    picked = [pick(line) for line in lines]
    findings = ENGINE.check(picked)["findings"]
    return picked, SUBSTITUTION.suggest(picked, findings)


class OptionsClearTheRest(unittest.TestCase):
    def test_conflict_produces_options(self):
        _picked, proposals = analyse("Zithromax tab 500mg", "Coumadin 5mg tab")
        self.assertTrue(proposals)
        self.assertTrue(proposals[0]["options"])

    def test_reconsider_targets_the_labelled_medicine(self):
        _picked, proposals = analyse("Zithromax tab 500mg", "Coumadin 5mg tab")
        self.assertEqual(proposals[0]["reconsider"]["brand_name"], "Zithromax")

    def test_options_do_not_conflict_with_the_rest(self):
        picked, proposals = analyse("Zithromax tab 500mg", "Coumadin 5mg tab")
        other = pick("Coumadin 5mg tab")
        for option in proposals[0]["options"]:
            trial = {
                "raw_line": "(test)",
                "candidate": {
                    "tier": option["tier"],
                    "product_id": option["product_id"],
                    "brand_name": option["brand_name"],
                    "strength": option["strength"],
                    "dosage_form": option["dosage_form"],
                },
            }
            self.assertEqual(ENGINE.check([other, trial])["findings"], [])

    def test_options_are_not_medicines_already_on_the_prescription(self):
        picked, proposals = analyse("Zithromax tab 500mg", "Coumadin 5mg tab")
        on_prescription = {(item["candidate"]["tier"], item["candidate"]["product_id"]) for item in picked}
        for option in proposals[0]["options"]:
            self.assertNotIn((option["tier"], option["product_id"]), on_prescription)

    def test_option_carries_a_reason(self):
        _picked, proposals = analyse("Zithromax tab 500mg", "Coumadin 5mg tab")
        for option in proposals[0]["options"]:
            self.assertIn("drug class", option["reason"])
            self.assertTrue(option["review_required"])

    def test_options_are_capped(self):
        _picked, proposals = analyse("Zithromax tab 500mg", "Coumadin 5mg tab")
        self.assertLessEqual(len(proposals[0]["options"]), 3)

    def test_options_are_distinct(self):
        _picked, proposals = analyse("Zithromax tab 500mg", "Coumadin 5mg tab")
        keys = [(option["product_id"]) for option in proposals[0]["options"]]
        self.assertEqual(len(keys), len(set(keys)))


class HonestRefusals(unittest.TestCase):
    def test_two_antibiotics_gets_no_swap_and_says_why(self):
        _picked, proposals = analyse("Zithromax tab 500mg", "Augmentin 1gm tab")
        entry = proposals[0]
        self.assertEqual(entry["options"], [])
        self.assertIn("infection", entry["note"])

    def test_no_clearing_option_is_reported_not_invented(self):
        _picked, proposals = analyse("Brufen 400mg tab", "Aggrex 75mg tab")
        entry = proposals[0]
        self.assertEqual(entry["options"], [])
        self.assertTrue(entry["note"])

    def test_no_conflict_means_no_proposals(self):
        _picked, proposals = analyse("Betaderm Cream", "Brufen 400mg tab")
        self.assertEqual(proposals, [])

    def test_advisory_is_attached_to_every_proposal(self):
        _picked, proposals = analyse("Zithromax tab 500mg", "Coumadin 5mg tab")
        for entry in proposals:
            self.assertIn("not an automatic replacement", entry["advisory"])
            self.assertIn("prescriber", entry["advisory"])

    def test_proposal_names_the_conflict(self):
        _picked, proposals = analyse("Zithromax tab 500mg", "Coumadin 5mg tab")
        self.assertEqual(proposals[0]["conflict_rule"], "label_caution")
        self.assertTrue(proposals[0]["conflict_title"])


if __name__ == "__main__":
    unittest.main()
