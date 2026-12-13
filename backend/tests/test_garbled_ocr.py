"""Step 6: a wide set of garbled OCR lines, including the three real ones.

Every case is a line the OCR engine could plausibly return for one of the
medicines on his own handwritten prescription, plus common Egyptian brands.
Each case is its own test so a regression names the exact line that broke.

    python3 -m unittest discover -s backend/tests -t backend -v
"""

import os
import sys
import unittest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from services.rx.fuzzy_match import get_index  # noqa: E402

INDEX = get_index()

# brand_contains: a fragment the resolved brand must contain
# generic_contains: a fragment the resolved generic must contain
# form: the expected dosage form
CASES = [
    # -- Congestal tab (real line 1) -------------------------------------
    dict(name="congestal_clean", line="Congestal tab", brand_contains="CONGEST"),
    dict(name="congestal_upper", line="CONGESTAL TAB", brand_contains="CONGEST"),
    dict(name="congestal_l_for_i", line="Congestai tab", brand_contains="CONGEST"),
    dict(name="congestal_e_for_c", line="Congcstal tab", brand_contains="CONGEST"),
    dict(name="congestal_zero_for_o", line="C0NGESTAL TAB", brand_contains="CONGEST"),
    dict(name="congestal_split_word", line="con gestal tab", brand_contains="CONGEST"),
    dict(name="congestal_dose_glued", line="Congestal tab 1x2", brand_contains="CONGEST"),
    dict(name="congestal_trailing_debris", line="Congestal tab Z A4 S", brand_contains="CONGEST"),
    dict(name="congestal_plural", line="Congestal tabs", brand_contains="CONGEST"),
    dict(name="congestal_missing_letter", line="Congestl tab", brand_contains="CONGEST"),
    dict(name="congestal_double_s", line="Congesstal tab", brand_contains="CONGEST"),
    dict(name="congestal_dot_after", line="Congestal. tab. 1 x 3", brand_contains="CONGEST"),

    # -- Zithromax tab 500mg 24 (real line 2) ----------------------------
    dict(name="zithromax_clean", line="Zithromax tab 500mg 24", brand_contains="ZITHRO", generic_contains="Azithromycin"),
    dict(name="zithromax_split_strength", line="Zithromax tab 500 mg", brand_contains="ZITHRO", generic_contains="Azithromycin"),
    dict(name="zithromax_no_form", line="Zithromax 500mg", brand_contains="ZITHRO", generic_contains="Azithromycin"),
    dict(name="zithromax_x_for_k", line="Zithromak tab 500mg", brand_contains="ZITHRO", generic_contains="Azithromycin"),
    dict(name="zithromax_l_for_i", line="Zlthromax tab 500mg", brand_contains="ZITHRO", generic_contains="Azithromycin"),
    dict(name="zithromax_one_for_i", line="Z1thromax tab 500mg", brand_contains="ZITHRO", generic_contains="Azithromycin"),
    dict(name="zithromax_S_for_5", line="Zithromax tab SO0mg", brand_contains="ZITHRO", generic_contains="Azithromycin"),
    dict(name="zithromax_O_for_0", line="Zithromax tab 5OOmg", brand_contains="ZITHRO", generic_contains="Azithromycin"),
    dict(name="zithromax_rn_for_m", line="Zithromax tab 500rng", brand_contains="ZITHRO", generic_contains="Azithromycin"),
    # His own example line. It resolves to Xithrone, the closest real name and
    # the same active ingredient, rather than the Zithromax spelling.
    dict(name="zithromax_his_example", line="xi thro tab z a4 s", brand_contains="ITHRO", generic_contains="Azithromycin"),
    dict(name="zithromax_two_for_z", line="2ithromax 500", brand_contains="ZITHRO", generic_contains="Azithromycin"),
    dict(name="zithromax_word_split", line="ZITHRO MAX TAB 500MG", brand_contains="ZITHRO", generic_contains="Azithromycin"),
    dict(name="zithromax_o_for_a", line="Zithromox tab 500mg", brand_contains="ZITHRO", generic_contains="Azithromycin"),
    dict(name="zithromax_extra_count", line="Zithromax tab 500mg 24 tabs", brand_contains="ZITHRO", generic_contains="Azithromycin"),
    dict(name="zithromax_s_for_x", line="Zithromas tab 500", brand_contains="ZITHRO", generic_contains="Azithromycin"),
    dict(name="zithromax_generic_only", line="azithromycin 500mg", generic_contains="Azithromycin"),

    # -- Betaderm Cream (real line 3) ------------------------------------
    dict(name="betaderm_clean", line="Betaderm Cream", brand_contains="BETADERM", form="Cream"),
    dict(name="betaderm_lower", line="betaderm cream 15g", brand_contains="BETADERM", form="Cream"),
    dict(name="betaderm_B_for_8", line="8etaderm cream", brand_contains="BETADERM", form="Cream"),
    dict(name="betaderm_3_for_e", line="Betaderm cr3am", brand_contains="BETADERM", form="Cream"),
    dict(name="betaderm_rn_for_m", line="Betaderm crearn", brand_contains="BETADERM"),
    dict(name="betaderm_rn_in_brand", line="Betaderrn Cream", brand_contains="BETADERM"),
    dict(name="betaderm_strength", line="BETADERM CREAM 0.1%", brand_contains="BETADERM", form="Cream"),
    dict(name="betaderm_t_for_c", line="Betaderm Cteam", brand_contains="BETADERM"),
    dict(name="betaderm_split", line="Beta derm cream", brand_contains="BETADERM"),
    dict(name="betaderm_glued_form", line="Betadermcream", brand_contains="BETADERM"),

    # -- other medicines a pharmacist sees every day ---------------------
    dict(name="augmentin_clean", line="Augmentin 1gm tab", brand_contains="AUGMENTIN", generic_contains="Amoxicillin"),
    dict(name="augmentin_garbled", line="Augmentln 1 gm tab", brand_contains="AUGMENTIN", generic_contains="Amoxicillin"),
    dict(name="brufen_clean", line="Brufen 400mg tab", brand_contains="BRUFEN", generic_contains="Ibuprofen"),
    dict(name="brufen_garbled", line="Brufen 4OOmg tab", brand_contains="BRUFEN", generic_contains="Ibuprofen"),
    dict(name="cataflam_garbled", line="Cataf1am 50mg tab", brand_contains="CATAFLAM"),
    dict(name="coumadin_garbled", line="Coumadln 5mg tab", brand_contains="COUMADIN", generic_contains="Warfarin"),
    dict(name="panadol_garbled", line="Panado1 500mg tab", brand_contains="PANADOL"),
]


class GarbledOcrLines(unittest.TestCase):
    maxDiff = None


def _make_test(case):
    def test(self):
        result = INDEX.match_line(case["line"])
        candidate = result["candidate"]
        self.assertIsNotNone(candidate, f"{case['line']!r} resolved to nothing")
        if "brand_contains" in case:
            self.assertIn(
                case["brand_contains"],
                (candidate["brand_name"] or "").upper(),
                f"{case['line']!r} resolved to {candidate['brand_name']} "
                f"({candidate['generic_name']}) at {candidate['confidence']}",
            )
        if "generic_contains" in case:
            self.assertIn(case["generic_contains"], candidate["generic_name"] or "")
        if "form" in case:
            self.assertEqual(candidate["dosage_form"], case["form"])
    return test


for _case in CASES:
    setattr(GarbledOcrLines, f"test_{_case['name']}", _make_test(_case))


class GarbledOcrInvariants(unittest.TestCase):
    def test_every_case_keeps_its_raw_line(self):
        for case in CASES:
            self.assertEqual(INDEX.match_line(case["line"])["raw_line"], case["line"])

    def test_every_case_reports_a_confidence(self):
        for case in CASES:
            candidate = INDEX.match_line(case["line"])["candidate"]
            self.assertIsNotNone(candidate)
            self.assertGreater(candidate["confidence"], 0.0)
            self.assertIn(candidate["band"], ("high", "medium", "low"))


if __name__ == "__main__":
    unittest.main()
