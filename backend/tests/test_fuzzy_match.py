"""Step 1 tests: a garbled OCR line must resolve to a real medicine.

Run from the repo root:

    python3 -m unittest discover -s backend/tests -t backend -v
"""

import os
import sys
import time
import unittest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from services.rx.fuzzy_match import MedicineIndex, get_index  # noqa: E402

INDEX = get_index()


def match(line):
    return INDEX.match_line(line)


def candidate(line):
    return match(line)["candidate"]


class RealPrescriptionLines(unittest.TestCase):
    """The three lines from his own handwritten prescription, clean and mangled."""

    def test_congestal_clean(self):
        result = candidate("Congestal tab")
        self.assertIsNotNone(result)
        self.assertEqual(result["brand_name"].upper(), "CONGESTAL")

    def test_congestal_mangled_by_ocr(self):
        result = candidate("CONGESTAL TAB Z A4 S")
        self.assertEqual(result["brand_name"].upper(), "CONGESTAL")
        self.assertIn(result["band"], ("high", "medium"))

    def test_congestal_with_digit_for_letter(self):
        result = candidate("congesta1 tab")
        self.assertEqual(result["brand_name"].upper(), "CONGESTAL")

    def test_zithromax_clean(self):
        result = candidate("Zithromax tab 500mg 24")
        self.assertEqual(result["brand_name"], "Zithromax")
        self.assertEqual(result["dosage_form"], "Tablet")
        self.assertTrue(result["strength_confirmed"])
        self.assertTrue(result["form_confirmed"])

    def test_zithromax_split_words(self):
        # The exact line he described: "xi thro tab z a4 s".
        result = candidate("xi thro tab z a4 s")
        self.assertIsNotNone(result)
        self.assertTrue(
            any(part in result["brand_name"].upper() for part in ("XITHRO", "ZITHRO")),
            f"expected a Zithromax-family brand, got {result['brand_name']}",
        )
        self.assertIn("Azithromycin", result["generic_names"])
        self.assertEqual(result["band"], "high")

    def test_zithromax_missing_letter(self):
        result = candidate("zithromak 500 mg")
        self.assertEqual(result["brand_name"], "Zithromax")
        self.assertTrue(result["strength_confirmed"])

    def test_zithromax_digit_for_letter(self):
        result = candidate("Z1THRQMAX 500")
        self.assertEqual(result["brand_name"], "Zithromax")
        self.assertEqual(result["dosage_form"], "Tablet")

    def test_betaderm_clean(self):
        result = candidate("Betaderm Cream")
        self.assertEqual(result["brand_name"], "Betaderm")
        self.assertEqual(result["dosage_form"], "Cream")

    def test_betaderm_digit_for_letter(self):
        result = candidate("8ETADERM 0.1%")
        self.assertEqual(result["brand_name"], "Betaderm")
        self.assertTrue(result["strength_confirmed"])

    def test_betaderm_garbled_form_word(self):
        result = candidate("betaderm cr3am")
        self.assertEqual(result["brand_name"], "Betaderm")
        self.assertEqual(result["dosage_form"], "Cream")


class GenericAndFallbackBehaviour(unittest.TestCase):
    def test_generic_name_scores_too(self):
        result = candidate("azithromycin 500mg")
        self.assertEqual(result["matched_on"], "generic")
        self.assertIn("Azithromycin", result["generic_names"])

    def test_unknown_medicine_line_still_returns_a_candidate(self):
        result = candidate("xyzzyq tab")
        self.assertIsNotNone(result, "a medicine-looking line must never come back empty")
        self.assertEqual(result["band"], "low")
        self.assertTrue(result["needs_review"])
        self.assertTrue(result["review_reason"])

    def test_no_name_tokens_returns_no_candidate(self):
        result = match("1 x 3")
        self.assertIsNone(result["candidate"])
        self.assertIn("no name-like text", result["review_reason"])

    def test_raw_line_is_kept_verbatim(self):
        raw = "  ZiThRoMaX   Tab  500 mg 24 "
        self.assertEqual(match(raw)["raw_line"], raw)

    def test_exact_scores_higher_than_garbled(self):
        clean = candidate("Zithromax tab 500mg 24")
        garbled = candidate("zithromak 500 mg")
        self.assertGreater(clean["score"], garbled["score"])

    def test_scores_stay_in_range(self):
        for line in ("Congestal tab", "xi thro tab z a4 s", "xyzzyq tab", "Augmentin 1 gm tab"):
            result = candidate(line)
            self.assertGreaterEqual(result["score"], 0.0)
            self.assertLessEqual(result["score"], 1.0)
            self.assertGreaterEqual(result["confidence"], 0.0)
            self.assertLessEqual(result["confidence"], 1.0)

    def test_matching_is_deterministic(self):
        self.assertEqual(match("xi thro tab z a4 s"), match("xi thro tab z a4 s"))

    def test_alternatives_are_distinct_products(self):
        result = match("zithromax 500")
        self.assertTrue(result["alternatives"])
        keys = [
            (item["tier"], item["product_id"])
            for item in [result["candidate"], *result["alternatives"]]
        ]
        self.assertEqual(len(keys), len(set(keys)))
        for other in result["alternatives"]:
            self.assertLessEqual(other["confidence"], result["candidate"]["confidence"])

    def test_strength_mismatch_is_flagged_for_review(self):
        result = candidate("Zithromax 1000 mg tab")
        self.assertTrue(result["needs_review"])
        self.assertIn("strength", result["review_reason"])

    def test_review_flag_present_when_weak(self):
        result = candidate("bdfrm tab")
        self.assertTrue(result["needs_review"])
        self.assertEqual(result["band"], "low")

    def test_index_reads_the_whole_catalogue(self):
        self.assertEqual(INDEX.product_count(), 14770)

    def test_database_is_opened_read_only(self):
        connection = INDEX._connect()
        with self.assertRaises(Exception):
            connection.execute("CREATE TABLE should_not_work (id INTEGER)")

    def test_matching_stays_fast(self):
        lines = ["xi thro tab z a4 s", "congesta1 tab", "betaderm cr3am", "zithromak 500"] * 8
        started = time.perf_counter()
        for line in lines:
            INDEX.match_line(line)
        self.assertLess(time.perf_counter() - started, 5.0)


class DefectsFoundOnTheEvaluationSet(unittest.TestCase):
    """Five defects that a smaller evaluation run surfaced, one test each."""

    def test_strength_spelled_out_in_the_product_name(self):
        # PANADOL EXTRA used to win here: the strength on the line was stripped
        # before matching and only the other row had a strength column.
        result = candidate("Panadol 500 mg tab")
        self.assertEqual(result["brand_name"], "Panadol 500 mg")
        self.assertTrue(result["strength_confirmed"])
        self.assertEqual(result["band"], "high")

    def test_second_product_with_the_strength_in_its_name(self):
        result = candidate("Telfast 180 mg")
        self.assertEqual(result["brand_name"], "Telfast 180 mg")

    def test_the_form_on_the_line_settles_the_tie(self):
        self.assertEqual(candidate("Otrivin spray")["dosage_form"], "Nasal spray")
        self.assertEqual(candidate("Declofenac gel")["dosage_form"], "Gel")
        self.assertEqual(candidate("Augmentin susp 457mg/5ml")["dosage_form"], "Suspension")

    def test_longer_brand_beats_the_shorter_one_it_starts_with(self):
        result = candidate("Glucophage Xr")
        self.assertEqual(result["brand_name"].upper(), "GLUCOPHAGE XR")

    def test_capsule_line_lands_on_the_row_that_has_the_ingredients(self):
        # The official ACAPRIL tablet carries no ingredient list, so the
        # enalapril and valsartan contraindication was never checked.
        result = candidate("Acapril cap 20mg")
        self.assertEqual(result["dosage_form"], "Capsule")
        self.assertTrue(result["has_composition"])
        self.assertTrue(result["generic_names"])


class ConfidenceBandsAreHonest(unittest.TestCase):
    def test_a_form_no_row_has_is_never_high_band(self):
        result = match("Congestal capsule")
        self.assertNotEqual(result["band"], "high")
        self.assertTrue(result["needs_review"])
        self.assertIn("form", result["review_reason"])

    def test_two_drug_families_that_close_are_flagged(self):
        result = match("xi thro tab z a4 s")
        self.assertTrue(result["needs_review"])
        self.assertIn("almost as close", result["review_reason"])

    def test_a_clear_pick_is_not_flagged_for_review(self):
        for line in (
            "Congestal tab",
            "Zithromax tab 500mg 24",
            "Betaderm Cream",
            "Panadol 500 mg tab",
            "Glucophage Xr",
            "Otrivin spray",
        ):
            self.assertFalse(match(line)["needs_review"], line)


if __name__ == "__main__":
    unittest.main()
