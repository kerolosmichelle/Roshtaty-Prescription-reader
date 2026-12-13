"""The two built-in demo samples, as named cases.

These are the first thing anyone clicks ("Try a sample prescription"), so they
are pinned here: the OCR text of each sample image, and the exact medicines the
page prints. A phantom line here is a card the user sees on the first click.

The text is the OCR output of the image in frontend/assets, recorded on
13 December 2026, so the test does not need Tesseract to run.
"""

import os
import sys
import unittest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from services.rx.pipeline import analyse_text  # noqa: E402

SAMPLE_ONE = """NORTHBRIDGE MEDICAL CENTER
Internal Medicine & Family Care
12 Nile Street, Zamalek | Tel: 02 2735 8890
Dr. Sarah Ahmed, MD
Consultant Internal Medicine
Patient: Omar Khaled Age: 34
1. Augmentin 625mg - 1 tab every 12 hours - for 7 days
2. Panadol 500mg - 2 tabs every 8 hours - for 3 days
3. Omeprazole 20mg - 1 cap before breakfast - for 14 days
4. Vitamin D3 1000IU - 1 tab daily - for 30 days
Advice
Drink plenty of water. Return if the fever persists for more than 3 days.
Doctor's Signature
This prescription is valid for 30 days from the date of issue."""

SAMPLE_TWO = """AL SHIFA CHILDREN'S CLINIC
Pediatrics & Child Health
48 El Horreya Road, Alexandria | Tel: 03 487 2210
Dr. Mona Hassan, MD
Consultant Pediatrician
Patient: Lina Youssef Age: 7
1. Zithromax 200mg - 5ml once daily - for 5 days
2. Ventolin inhaler 100mcg - 2 puffs every 6 hours - as needed
3. Cetirizine 10mg - 1 tab at bedtime - for 10 days
Advice
Keep the child hydrated and avoid cold drinks for one week.
Doctor's Signature
This prescription is valid for 30 days from the date of issue."""

# What each page actually prints.
PRINTED_ONE = ["Augmentin", "Panadol", "EPIRAZOLE", "Vitamin A&E"]
PRINTED_TWO = ["Zithromax", "Ventolin", "Zyrtec"]


class DemoSampleOne(unittest.TestCase):
    def setUp(self):
        self.result = analyse_text(SAMPLE_ONE)

    def test_only_the_printed_medicines_are_returned(self):
        brands = [medicine["brand_name"] for medicine in self.result["medicines"]]
        self.assertEqual(len(brands), 4, brands)

    def test_the_medicines_are_the_ones_on_the_page(self):
        brands = [medicine["brand_name"] for medicine in self.result["medicines"]]
        for expected in PRINTED_ONE:
            self.assertTrue(any(expected.lower() in (brand or "").lower() for brand in brands), brands)

    def test_the_address_is_not_a_medicine(self):
        raws = " | ".join(medicine["raw_line"] for medicine in self.result["medicines"])
        self.assertNotIn("Nile Street", raws)
        self.assertNotIn("Tel:", raws)

    def test_the_advice_line_is_not_a_medicine(self):
        raws = " | ".join(medicine["raw_line"] for medicine in self.result["medicines"])
        self.assertNotIn("Drink plenty", raws)

    def test_the_footer_is_not_a_medicine(self):
        raws = " | ".join(medicine["raw_line"] for medicine in self.result["medicines"])
        self.assertNotIn("valid for", raws)

    def test_the_department_is_not_a_medicine(self):
        raws = " | ".join(medicine["raw_line"] for medicine in self.result["medicines"])
        self.assertNotIn("Family Care", raws)


class DemoSampleTwo(unittest.TestCase):
    def setUp(self):
        self.result = analyse_text(SAMPLE_TWO)

    def test_only_the_printed_medicines_are_returned(self):
        brands = [medicine["brand_name"] for medicine in self.result["medicines"]]
        self.assertEqual(len(brands), 3, brands)

    def test_the_medicines_are_the_ones_on_the_page(self):
        brands = [medicine["brand_name"] for medicine in self.result["medicines"]]
        for expected in PRINTED_TWO:
            self.assertTrue(any(expected.lower() in (brand or "").lower() for brand in brands), brands)

    def test_the_address_and_department_are_not_medicines(self):
        raws = " | ".join(medicine["raw_line"] for medicine in self.result["medicines"])
        self.assertNotIn("Horreya Road", raws)
        self.assertNotIn("Child Health", raws)

    def test_the_advice_line_is_not_a_medicine(self):
        raws = " | ".join(medicine["raw_line"] for medicine in self.result["medicines"])
        self.assertNotIn("Keep the child", raws)

    def test_no_conflict_card_comes_from_the_header(self):
        for finding in self.result["interactions"]:
            titles = " ".join(medicine["raw_line"] for medicine in finding["medicines"])
            self.assertNotIn("Road", titles)
            self.assertNotIn("Health", titles)


if __name__ == "__main__":
    unittest.main()


class EmptyAnswerContract(unittest.TestCase):
    """A line with no product is shown with a status, never dropped silently."""

    def test_a_line_with_no_product_carries_a_status_and_a_reason(self):
        result = analyse_text("Rx\n1. Augmentin 625mg tab\n2. ###\n")
        self.assertTrue(result["medicines"])
        for medicine in result["medicines"]:
            self.assertIn(medicine.get("status"), ("resolved", "not_in_database"))

    def test_a_resolved_medicine_says_so(self):
        result = analyse_text("Rx\n1. Augmentin 625mg tab\n")
        self.assertEqual(result["medicines"][0]["status"], "resolved")

    def test_a_line_with_no_name_like_text_is_shown_not_dropped(self):
        result = analyse_text("Rx\n1. Augmentin 625mg tab\n2. 12 34 56\n")
        kinds = [line["kind"] for line in result["lines"]]
        self.assertIn("noise", kinds)
        self.assertTrue(all("status" in medicine for medicine in result["medicines"]))
