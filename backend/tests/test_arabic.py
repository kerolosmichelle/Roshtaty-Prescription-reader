"""Arabic input: digits, dosage words, parsing and the matcher.

Everything here is Arabic text as an Egyptian prescription carries it: Arabic
brand names, Arabic dosage forms and timing, Arabic-Indic digits, and the letter
variants a second keyboard or a second OCR reading gives.
"""

import os
import re
import sys
import unittest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from ocr_languages import resolve_languages  # noqa: E402
from parser import parse_prescription  # noqa: E402
from services.rx import normalize  # noqa: E402
from services.rx.fuzzy_match import get_index  # noqa: E402
from services.rx import messages  # noqa: E402
from services.rx.line_filter import classify_line, classify_lines  # noqa: E402
from services.rx.pipeline import _localise, analyse_text  # noqa: E402

INDEX = get_index()


class ArabicDigits(unittest.TestCase):
    def test_arabic_indic_digits_become_latin(self):
        self.assertEqual(normalize.fold_digits("٥٠٠"), "500")
        self.assertEqual(normalize.fold_digits("١٢٣٤٥٦٧٨٩٠"), "1234567890")

    def test_persian_digits_become_latin(self):
        self.assertEqual(normalize.fold_digits("۱۲۳"), "123")

    def test_arabic_decimal_mark_is_a_point(self):
        self.assertEqual(normalize.fold_digits("٢.٥"), "2.5")
        self.assertEqual(normalize.fold_digits("٢٫٥"), "2.5")

    def test_bidi_marks_from_ocr_are_removed(self):
        self.assertEqual(normalize.fold_digits("\u200f٥٠٠\u200e"), "500")


class ArabicWords(unittest.TestCase):
    def test_dosage_forms_are_recognised(self):
        self.assertEqual(normalize.forms("٣ أقراص"), {"tablet"})
        self.assertEqual(normalize.forms("كبسولة"), {"capsule"})
        self.assertEqual(normalize.forms("شراب"), {"syrup"})
        self.assertEqual(normalize.forms("نقط"), {"drops"})
        self.assertEqual(normalize.forms("لبوس"), {"suppository"})
        self.assertEqual(normalize.forms("مرهم"), {"ointment"})

    def test_strength_with_an_arabic_unit(self):
        self.assertEqual(normalize.strengths("أبيمول ٥٠٠ مجم"), {"500MG"})
        self.assertEqual(normalize.strengths("سيتال ١٢٠ مل"), {"120ML"})

    def test_a_name_keeps_only_the_name(self):
        self.assertEqual(
            normalize.name_tokens("أبيمول ٥٠٠ مجم قرص ٣ مرات يوميا لمدة ٥ أيام"),
            ["ابيمول"],
        )

    def test_the_arabic_article_is_dropped_on_both_sides(self):
        self.assertEqual(normalize.fold("القرص"), "قرص")
        self.assertEqual(normalize.compact("أبيمول"), normalize.compact("الابيمول"))

    def test_letter_variants_fold_together(self):
        self.assertEqual(normalize.fold("أدول"), normalize.fold("ادول"))
        self.assertEqual(normalize.fold("سيتال"), normalize.fold("سيتال"))


class ArabicPrescription(unittest.TestCase):
    TEXT = """د. أحمد حسن - عيادة عمرانية
اسم المريض: كيرلس مشيل
السن: ١٨
روشتة
١- أبيمول ٥٠٠ مجم قرص ٣ مرات يوميا لمدة ٥ أيام
٢- سيتال شراب ملعقة صغيرة كل ٨ ساعات
٣- بيبانثين مرهم بعد الأكل
"""

    def setUp(self):
        self.result = parse_prescription(self.TEXT)

    def medicine(self, name):
        return next(item for item in self.result["medicines"] if item["name"] == name)

    def test_every_medicine_line_is_parsed(self):
        names = [item["name"] for item in self.result["medicines"]]
        self.assertEqual(names, ["أبيمول", "سيتال", "بيبانثين"])

    def test_strength_and_form(self):
        abimol = self.medicine("أبيمول")
        self.assertEqual(abimol["strength"], "500 mg")
        self.assertEqual(abimol["form"], "Tablet")

    def test_frequency_and_duration(self):
        abimol = self.medicine("أبيمول")
        self.assertEqual(abimol["frequency"], "3 times daily")
        self.assertEqual(abimol["duration"], "5 days")

    def test_every_eight_hours_and_a_spoon(self):
        cetal = self.medicine("سيتال")
        self.assertEqual(cetal["frequency"], "Every 8 hours")
        self.assertEqual(cetal["dose"], "1 tsp")

    def test_instruction_after_food(self):
        self.assertEqual(self.medicine("بيبانثين")["instructions"], "After meals")

    def test_patient_fields(self):
        self.assertEqual(self.result["patient"]["name"], "كيرلس مشيل")
        self.assertEqual(self.result["patient"]["age"], "18 years")

    def test_the_letterhead_is_not_a_medicine(self):
        for item in self.result["medicines"]:
            self.assertNotIn("عيادة", item["name"])


class ArabicFrequencyWording(unittest.TestCase):
    def frequency(self, line):
        return parse_prescription(f"روشتة\n١- {line}\n")["medicines"][0]["frequency"]

    def test_once_a_day(self):
        self.assertEqual(self.frequency("أبيمول ٥٠٠ مجم قرص مرة يوميا"), "Once daily")

    def test_twice_a_day(self):
        self.assertEqual(self.frequency("أبيمول ٥٠٠ مجم قرص مرتين يوميا"), "Twice daily")

    def test_three_times_a_day(self):
        self.assertEqual(self.frequency("أبيمول ٥٠٠ مجم قرص ٣ مرات يوميا"), "3 times daily")

    def test_every_eight_hours(self):
        self.assertEqual(self.frequency("أبيمول ٥٠٠ مجم قرص كل ٨ ساعات"), "Every 8 hours")

    def test_daily(self):
        self.assertEqual(self.frequency("أبيمول ٥٠٠ مجم قرص يوميا"), "Once daily")

    def test_word_number_three_times(self):
        self.assertEqual(self.frequency("أبيمول ٥٠٠ مجم قرص ثلاث مرات يوميا"), "3 times daily")


class ArabicInstructions(unittest.TestCase):
    def instructions(self, line):
        return parse_prescription(f"روشتة\n١- {line}\n")["medicines"][0]["instructions"]

    def test_before_food(self):
        self.assertEqual(self.instructions("أبيمول ٥٠٠ مجم قرص قبل الأكل"), "Before meals")

    def test_after_food(self):
        self.assertEqual(self.instructions("أبيمول ٥٠٠ مجم قرص بعد الأكل"), "After meals")

    def test_duration_in_days(self):
        medicine = parse_prescription("روشتة\n١- أبيمول ٥٠٠ مجم قرص لمدة ٥ أيام\n")["medicines"][0]
        self.assertEqual(medicine["duration"], "5 days")


class ArabicLineLabels(unittest.TestCase):
    def test_a_medicine_line_is_a_medicine(self):
        self.assertEqual(classify_line("أبيمول ٥٠٠ مجم قرص ٣ مرات يوميا")["kind"], "medicine")

    def test_a_letterhead_is_not_a_medicine(self):
        self.assertEqual(classify_line("عيادة عمرانية للأسنان")["kind"], "doctor")

    def test_a_patient_line_is_a_patient(self):
        self.assertEqual(classify_line("اسم المريض: كيرلس مشيل")["kind"], "patient")

    def test_the_rx_marker(self):
        self.assertEqual(classify_line("روشتة")["kind"], "rx_marker")


class ArabicPageFurniture(unittest.TestCase):
    """The header of an Arabic page is never a medicine.

    On a real Arabic page these lines were matched as drugs: the hospital became
    Eltroxin, the department became Asmalair, the doctor's name became Nortens.
    """

    def test_hospital_name(self):
        self.assertEqual(classify_line("مستشفى الشفاء التخصصي")["kind"], "doctor")

    def test_department(self):
        self.assertEqual(classify_line("قسم القلب والصدر")["kind"], "doctor")

    def test_doctor_with_a_title(self):
        self.assertEqual(classify_line("د. نورهان عادل")["kind"], "doctor")

    def test_doctor_with_a_garbled_title(self):
        self.assertEqual(classify_line("ل نورهان عادل")["kind"], "doctor")

    def test_address_and_phone(self):
        self.assertEqual(
            classify_line("8 شارع قصر العيني, القاهرة | ت: 4411236402")["kind"], "doctor"
        )

    def test_a_name_above_the_rx_block_is_furniture(self):
        page = "ل نورهان عادل\nروشتة\n١- أبيمول ٥٠٠ مجم قرص ٣ مرات يوميا\n"
        labels = classify_lines(page)
        self.assertEqual(labels[0]["kind"], "doctor")
        self.assertEqual(labels[1]["kind"], "rx_marker")
        self.assertEqual(labels[2]["kind"], "medicine")

    def test_a_medicine_with_a_dose_above_the_marker_stays_a_medicine(self):
        labels = classify_lines("أبيمول ٥٠٠ مجم قرص\nروشتة\n")
        self.assertEqual(labels[0]["kind"], "medicine")

    def test_a_medicine_line_that_names_a_hospital_is_still_a_medicine(self):
        self.assertEqual(classify_line("أبيمول ٥٠٠ مجم قرص مستشفى")["kind"], "medicine")



class ArabicMedicineNames(unittest.TestCase):
    """An Arabic line should reach the product the English line reaches."""

    def test_arabic_brand_names_resolve(self):
        for line, brand in (
            ("أبيمول ٥٠٠ مجم قرص", "Abimol"),
            ("فلاجيل ٥٠٠ مجم", "Flagyl"),
            ("بروفين ٤٠٠ مجم قرص", "Brufen"),
        ):
            match = INDEX.match_line(line)
            self.assertIsNotNone(match["candidate"], line)
            self.assertEqual(match["candidate"]["brand_name"].lower(), brand.lower(), line)

    def test_an_arabic_line_and_its_english_line_agree(self):
        arabic = INDEX.match_line("أبيمول ٥٠٠ مجم قرص")
        english = INDEX.match_line("Abimol 500mg tab")
        self.assertEqual(arabic["candidate"]["brand_name"], english["candidate"]["brand_name"])

    def test_arabic_indic_digits_do_not_break_a_name(self):
        match = INDEX.match_line("أبيمول ٥٠٠")
        self.assertEqual(match["candidate"]["brand_name"], "Abimol")


class OcrLanguage(unittest.TestCase):
    def test_arabic_aliases(self):
        self.assertEqual(resolve_languages("ar", {"eng", "ara"}), "ara")
        self.assertEqual(resolve_languages("arabic", {"eng", "ara"}), "ara")
        self.assertEqual(resolve_languages("ara", {"eng", "ara"}), "ara")

    def test_english_and_arabic_together(self):
        self.assertEqual(resolve_languages("eng+ar", {"eng", "ara"}), "eng+ara")
        self.assertEqual(resolve_languages("ar,en", {"eng", "ara"}), "ara+eng")

    def test_default_is_english_and_arabic_when_both_are_installed(self):
        self.assertEqual(resolve_languages(None, {"eng", "ara", "osd"}), "eng+ara")

    def test_default_is_english_when_arabic_is_not_installed(self):
        self.assertEqual(resolve_languages(None, {"eng", "osd"}), "eng")

    def test_a_language_that_is_not_installed_is_an_error(self):
        with self.assertRaises(ValueError):
            resolve_languages("arabic", {"eng"})

    def test_an_unknown_language_is_an_error(self):
        with self.assertRaises(ValueError):
            resolve_languages("klingon", {"eng"})


class ArabicLocaliserShapes(unittest.TestCase):
    """The Arabic localiser must survive every line shape the API returns.

    A line that resolves to nothing carries "reason", not "review_reason"; a
    direct [] read on the missing key would have been a 500 on any Arabic
    request that had such a line.
    """

    def localise(self, medicines):
        result = {
            "disclaimer": "",
            "review_notice": "",
            "interactions": [],
            "unchecked": [],
            "substitutions": [],
            "medicines": medicines,
        }
        _localise(result)
        return result

    def test_a_not_in_database_line_is_localised(self):
        result = self.localise(
            [
                {
                    "status": "not_in_database",
                    "brand_name": None,
                    "reason": "not in the database: no product name or ingredient matches ZORBLAX",
                    "unknown_words": ["ZORBLAX"],
                }
            ]
        )
        self.assertRegex(result["medicines"][0]["reason"], r"[\u0600-\u06ff]")
        self.assertIn("ZORBLAX", result["medicines"][0]["reason"])

    def test_a_line_with_no_name_like_text_gets_its_own_reason(self):
        result = self.localise(
            [{"status": "not_in_database", "brand_name": None, "reason": "the line has no name-like text"}]
        )
        self.assertRegex(result["medicines"][0]["reason"], r"[\u0600-\u06ff]")

    def test_a_medicine_without_a_review_reason_does_not_raise(self):
        result = self.localise([{"status": "resolved", "brand_name": "Augmentin"}])
        self.assertEqual(result["medicines"][0]["review_reason"], "")

    def test_missing_optional_blocks_do_not_raise(self):
        result = {"medicines": [{"status": "resolved", "review_reason": "weak text similarity to this product"}]}
        _localise(result)
        self.assertRegex(result["medicines"][0]["review_reason"], r"[\u0600-\u06ff]")

    def test_a_finding_without_optional_fields_does_not_raise(self):
        result = {
            "interactions": [{"rule": "label_caution", "severity": "medium", "ingredients": ["A", "B"]}],
            "medicines": [],
        }
        _localise(result)
        self.assertRegex(result["interactions"][0]["title"], r"[\u0600-\u06ff]")


class ArabicGeneratedText(unittest.TestCase):
    """The sentences the API writes itself, not the OCR text."""

    TEXT = "Rx\n1- Ciprofloxacin 500mg tab\n2- Tizanidine 2mg tab\n3- Ciproxin 500mg tab\n"

    def arabic(self):
        return analyse_text(self.TEXT, language="ar")

    def test_the_disclaimer_is_arabic(self):
        self.assertRegex(self.arabic()["disclaimer"], r"[\u0600-\u06ff]")

    def test_every_finding_is_arabic(self):
        for finding in self.arabic()["interactions"]:
            self.assertRegex(finding["title"], r"[\u0600-\u06ff]")
            self.assertRegex(finding["message"], r"[\u0600-\u06ff]")
            self.assertIn(finding["severity_label"], {"خطير", "متوسط", "منخفض"})

    def test_drug_names_are_not_translated(self):
        finding = next(
            item for item in self.arabic()["interactions"] if item["rule"] == "label_caution"
        )
        self.assertIn("Ciprofloxacin", finding["title"])
        self.assertIn("Tizanidine", finding["title"])

    def test_the_quote_stays_english_with_an_arabic_note(self):
        finding = next(
            item for item in self.arabic()["interactions"] if item["rule"] == "label_caution"
        )
        self.assertTrue(finding["evidence"]["label_quote"])
        self.assertIn("بالإنجليزية", finding["message"])

    def test_review_reasons_are_arabic(self):
        for medicine in self.arabic()["medicines"]:
            if medicine["review_reason"]:
                self.assertRegex(medicine["review_reason"], r"[\u0600-\u06ff]")

    def test_english_output_is_untouched(self):
        result = analyse_text(self.TEXT)
        self.assertTrue(result["disclaimer"].startswith("Every line that looks like a medicine"))
        self.assertIn(
            "Label interaction: Ciprofloxacin with Tizanidine",
            [finding["title"] for finding in result["interactions"]],
        )
        for finding in result["interactions"]:
            self.assertNotIn("severity_label", finding)

    def test_language_codes(self):
        self.assertEqual(messages.language_code("ar"), "ar")
        self.assertEqual(messages.language_code("ar-EG"), "ar")
        self.assertEqual(messages.language_code("Arabic"), "ar")
        self.assertEqual(messages.language_code("عربي"), "ar")
        self.assertEqual(messages.language_code("en-GB"), "en")
        self.assertEqual(messages.language_code(None), "en")


if __name__ == "__main__":
    unittest.main()
