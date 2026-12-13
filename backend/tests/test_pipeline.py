"""Step 5 tests: the pipeline behind the API and the endpoint the UI calls."""

import os
import sys
import unittest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from services.rx.pipeline import analyse_text  # noqa: E402

PRESCRIPTION = """Dr. Ahmed Hassan
Omrania Clinic
Patient Name: Kerolos Michelle
Age: 18
Date: 12/12/2026
Rx
1- xi thro tab z a4 s
2- Congestal tab
3- Betaderm Cream
1 x 2 after meals
"""

CONFLICT = """Patient Name: Kerolos Michelle
Rx
1- Zithromax tab 500mg
2- Augmentin 1gm tab
3- Congestal tab
"""


class LetterheadIsNotAMedicine(unittest.TestCase):
    def test_department_lines_do_not_become_medicines(self):
        result = analyse_text("Internal Medicine\nFamily Medicine\nCongestal tab\n")
        brands = [medicine["brand_name"] for medicine in result["medicines"]]
        self.assertEqual(len(brands), 1, brands)
        self.assertIn("CONGESTAL", brands[0].upper())


class PipelineShape(unittest.TestCase):
    def setUp(self):
        self.result = analyse_text(PRESCRIPTION, "Kerolos Michelle")

    def test_all_sections_are_present(self):
        for key in ("lines", "medicines", "interactions", "substitutions", "unchecked",
                    "stats", "disclaimer", "review_notice"):
            self.assertIn(key, self.result)

    def test_the_three_real_lines_are_matched(self):
        brands = [medicine["brand_name"] for medicine in self.result["medicines"]]
        self.assertEqual(len(brands), 3)
        self.assertTrue(any("XITHRO" in brand.upper() for brand in brands))
        self.assertIn("CONGESTAL", brands)
        self.assertIn("Betaderm", brands)

    def test_every_medicine_keeps_its_raw_line_and_band(self):
        for medicine in self.result["medicines"]:
            self.assertTrue(medicine["raw_line"])
            self.assertIn(medicine["band"], ("high", "medium", "low"))
            self.assertIsNotNone(medicine["confidence"])

    def test_patient_line_is_not_matched(self):
        kinds = {line["index"]: line["kind"] for line in self.result["lines"]}
        patient_lines = [index for index, kind in kinds.items() if kind == "patient"]
        matched_lines = {medicine["line_index"] for medicine in self.result["medicines"]}
        self.assertTrue(patient_lines)
        self.assertFalse(set(patient_lines) & matched_lines)

    def test_line_kinds_are_reported(self):
        kinds = [line["kind"] for line in self.result["lines"]]
        self.assertIn("doctor", kinds)
        self.assertIn("patient", kinds)
        self.assertIn("rx_marker", kinds)
        self.assertIn("medicine", kinds)
        self.assertIn("instruction", kinds)

    def test_stats_match_the_content(self):
        stats = self.result["stats"]
        self.assertEqual(stats["medicine_lines"], len(self.result["medicines"]))
        self.assertEqual(stats["interactions"], len(self.result["interactions"]))
        self.assertEqual(stats["unchecked"], len(self.result["unchecked"]))

    def test_disclaimer_and_review_notice_are_returned(self):
        self.assertIn("not a prescribing authority", self.result["disclaimer"])
        self.assertIn("not a prescribing authority", self.result["review_notice"])

    def test_product_without_ingredients_is_reported(self):
        brands = [item["brand_name"] for item in self.result["unchecked"]]
        self.assertIn("CONGESTAL", brands)

    def test_empty_text_is_refused(self):
        with self.assertRaises(ValueError):
            analyse_text("   ")


class Endpoint(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from flask import Flask
        except ImportError:  # pragma: no cover - Flask is a runtime dependency
            raise unittest.SkipTest("Flask is not installed here")
        from api.v1.routes.analysis import analysis_bp

        cls.app = Flask(__name__)
        cls.app.register_blueprint(analysis_bp)
        cls.client = cls.app.test_client()

    def test_conflicts_are_returned_over_http(self):
        response = self.client.post("/api/v1/analysis/prescription",
                                    json={"text": CONFLICT, "patient_name": "Kerolos Michelle"})
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertTrue(payload["success"])
        rules = [finding["rule"] for finding in payload["interactions"]]
        self.assertIn("two_antibiotics", rules)

    def test_endpoint_returns_options_or_an_explanation(self):
        payload = self.client.post("/api/v1/analysis/prescription",
                                   json={"text": CONFLICT}).get_json()
        self.assertTrue(payload["substitutions"])
        for proposal in payload["substitutions"]:
            self.assertTrue(proposal["options"] or proposal["note"])

    def test_endpoint_rejects_missing_text(self):
        response = self.client.post("/api/v1/analysis/prescription", json={})
        self.assertEqual(response.status_code, 400)

    def test_endpoint_rejects_long_text(self):
        response = self.client.post("/api/v1/analysis/prescription", json={"text": "A" * 25000})
        self.assertEqual(response.status_code, 413)


if __name__ == "__main__":
    unittest.main()
