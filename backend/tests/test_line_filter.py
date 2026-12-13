"""Step 2 tests: only medicine lines may reach the drug matcher."""

import os
import sys
import unittest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from services.rx.line_filter import classify_line, classify_lines, medicine_lines  # noqa: E402


def kind(line, hints=None):
    return classify_line(line, hints)["kind"]


class PatientDataIsProtected(unittest.TestCase):
    def test_labelled_patient_name(self):
        self.assertEqual(kind("Patient Name: Kerolos Michelle"), "patient")

    def test_name_label(self):
        self.assertEqual(kind("Name : Ahmed Hassan"), "patient")

    def test_age_line(self):
        self.assertEqual(kind("Age: 18 years"), "patient")

    def test_sex_line(self):
        self.assertEqual(kind("Sex: Male"), "patient")

    def test_phone_line(self):
        self.assertEqual(kind("Tel: 01012345678"), "patient")

    def test_bare_name_line_after_a_labelled_name(self):
        text = "Patient: Kerolos Michelle\nKerolos Michelle\nCongestal tab"
        kinds = [item["kind"] for item in classify_lines(text)]
        self.assertEqual(kinds[1], "patient")
        self.assertEqual(kinds[2], "medicine")

    def test_bare_name_line_kept_out_of_the_medicine_list(self):
        text = "Name: Kerolos Michelle\nKerolos Michelle\nZithromax tab 500mg"
        matched = medicine_lines(text)
        self.assertEqual(len(matched), 1)
        self.assertIn("Zithromax", matched[0]["raw"])


class NonMedicineLines(unittest.TestCase):
    def test_date_line(self):
        self.assertEqual(kind("Date: 12/12/2026"), "date")

    def test_bare_date_line(self):
        self.assertEqual(kind("12/12/2026"), "date")

    def test_doctor_line(self):
        self.assertEqual(kind("Dr. Ahmed Hassan"), "doctor")

    def test_clinic_letterhead(self):
        self.assertEqual(kind("Omrania Clinic - 6th of October"), "doctor")

    def test_instruction_line_with_meals(self):
        self.assertEqual(kind("1 tab after meals"), "instruction")

    def test_instruction_line_with_schedule(self):
        self.assertEqual(kind("1 x 3 for 5 days"), "instruction")

    def test_instruction_line_starting_with_take(self):
        self.assertEqual(kind("Take 1 tab every 8 hours"), "instruction")

    def test_rx_marker(self):
        self.assertEqual(kind("Rx"), "rx_marker")

    def test_blank_line(self):
        self.assertEqual(kind("   "), "empty")

    def test_rule_of_marks(self):
        self.assertEqual(kind("-----"), "noise")


class MedicineLines(unittest.TestCase):
    def test_congestal_line(self):
        self.assertEqual(kind("Congestal tab"), "medicine")

    def test_zithromax_line(self):
        self.assertEqual(kind("Zithromax tab 500mg 24"), "medicine")

    def test_betaderm_line(self):
        self.assertEqual(kind("Betaderm Cream"), "medicine")

    def test_garbled_medicine_line(self):
        self.assertEqual(kind("xi thro tab z a4 s"), "medicine")

    def test_medicine_line_with_instructions(self):
        self.assertEqual(kind("Augmentin 1gm tab 1x2 after meals"), "medicine")

    def test_every_line_gets_a_label(self):
        text = "Dr. X\nPatient: Y\n12/12/2026\nRx\nCongestal tab\n1 x 2\n"
        labels = classify_lines(text)
        self.assertEqual(len(labels), 7)
        for label in labels:
            self.assertTrue(label["kind"])
            self.assertTrue(label["reason"])


class LetterheadIsNotAMedicine(unittest.TestCase):
    """A department line used to reach the drug matcher as a medicine."""

    def test_internal_medicine(self):
        self.assertEqual(kind("Internal Medicine"), "doctor")

    def test_family_medicine(self):
        self.assertEqual(kind("Family Medicine"), "doctor")

    def test_department_line(self):
        self.assertEqual(kind("Internal Medicine Department"), "doctor")

    def test_a_real_medicine_line_is_still_a_medicine(self):
        self.assertEqual(kind("Augmentin 1 gm tab"), "medicine")
        self.assertEqual(kind("Congestal tab"), "medicine")


if __name__ == "__main__":
    unittest.main()
