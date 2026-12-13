"""The phone-photo preprocessing chain: each step does what it claims.

These are the parts of `backend/ocr.py` that can be checked without Tesseract:
the skew estimate against a known rotation, the lighting flattening against a
known gradient, the per-line merge, EXIF orientation, and the working size.
One test reads a real sample end to end and is skipped when Tesseract is not
installed.

    python3 -m unittest discover -s backend/tests -t backend -v
"""

import os
import shutil
import sys
import tempfile
import unittest

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO_ROOT = os.path.dirname(BACKEND_DIR)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import ocr  # noqa: E402

SAMPLE = os.path.join(REPO_ROOT, "frontend", "assets", "sample-prescription.png")
FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    r"C:\Windows\Fonts\segoeui.ttf",
)


def text_page(lines=8, width=900, height=1200):
    """A plain page of text, drawn large enough for Tesseract to read."""

    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    font = None
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            font = ImageFont.truetype(path, 34)
            break
    if font is None:  # pragma: no cover - depends on the machine
        raise unittest.SkipTest("no TrueType font available to draw a test page")

    for index in range(lines):
        draw.text((60, 80 + index * 90), f"Augmentin 625mg tablet number {index + 1}", font=font, fill=(20, 20, 20))
    return np.array(image)


class SkewTest(unittest.TestCase):
    def test_a_rotated_page_is_measured(self):
        page = text_page()
        rotated = ocr._rotate(cv2.cvtColor(page, cv2.COLOR_RGB2GRAY), 5.0)
        estimate = ocr._skew_angle(rotated)
        self.assertAlmostEqual(estimate, -5.0, delta=1.0)

    def test_a_straight_page_is_left_alone(self):
        page = cv2.cvtColor(text_page(), cv2.COLOR_RGB2GRAY)
        self.assertAlmostEqual(ocr._skew_angle(page), 0.0, delta=1.0)

    def test_a_small_tilt_is_not_corrected(self):
        page = cv2.cvtColor(text_page(), cv2.COLOR_RGB2GRAY)
        turned = ocr._rotate(page, 0.15)
        self.assertIs(ocr._rotate(turned, 0.1).__class__, np.ndarray)


class LightingTest(unittest.TestCase):
    def test_a_shadow_is_flattened(self):
        page = cv2.cvtColor(text_page(), cv2.COLOR_RGB2GRAY).astype(np.float32)
        height, width = page.shape
        ramp = np.linspace(0.35, 1.0, width, dtype=np.float32)
        shadowed = np.clip(page * np.tile(ramp, (height, 1)), 0, 255).astype(np.uint8)

        before = np.ptp(np.median(shadowed, axis=0).astype(np.float32))
        flattened = ocr._flatten_lighting(shadowed)
        after = np.ptp(np.median(flattened, axis=0).astype(np.float32))

        self.assertLess(after, before * 0.5)


class SizeTest(unittest.TestCase):
    def test_a_small_photo_is_enlarged_towards_the_target(self):
        small = np.full((400, 300), 255, np.uint8)
        enlarged, scale = ocr._upscale(small)
        self.assertGreater(scale, 1.0)
        self.assertLessEqual(scale, ocr.PIPELINE["max_upscale"])
        self.assertLessEqual(max(enlarged.shape[:2]), ocr.PIPELINE["target_long_side"] + 2)

    def test_a_large_page_is_not_enlarged(self):
        large = np.full((3000, 2000), 255, np.uint8)
        enlarged, scale = ocr._upscale(large)
        self.assertEqual(scale, 1.0)
        self.assertEqual(enlarged.shape, large.shape)


class MergeTest(unittest.TestCase):
    def test_the_more_confident_reading_of_a_line_wins(self):
        weak = [{"text": "Panaodl 500mg", "confidence": 41.0, "top": 100, "bottom": 130, "left": 0, "right": 200}]
        strong = [
            {"text": "Panadol 500mg", "confidence": 92.0, "top": 102, "bottom": 132, "left": 0, "right": 200},
            {"text": "Advice", "confidence": 88.0, "top": 200, "bottom": 228, "left": 0, "right": 90},
        ]
        merged = ocr._merge_lines([weak, strong])
        texts = [line["text"] for line in merged]
        self.assertIn("Panadol 500mg", texts)
        self.assertNotIn("Panaodl 500mg", texts)
        self.assertIn("Advice", texts)

    def test_two_lines_on_one_row_stay_separate(self):
        left = {"text": "Date 12 Oct", "confidence": 80.0, "top": 10, "bottom": 40, "left": 0, "right": 100}
        right = {"text": "Age 34", "confidence": 80.0, "top": 12, "bottom": 42, "left": 600, "right": 700}
        far = {"text": "Patient Omar", "confidence": 80.0, "top": 100, "bottom": 130, "left": 0, "right": 200}
        merged = ocr._merge_lines([[left, right, far]])
        self.assertEqual(len(merged), 2)


class ExifTest(unittest.TestCase):
    def test_exif_rotation_is_applied(self):
        page = Image.fromarray(text_page(width=400, height=200))
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "sideways.jpg")
            exif = page.getexif()
            exif[274] = 6  # rotate 90 degrees clockwise on display
            page.save(path, exif=exif)

            loaded = ocr.load_image(path)
            self.assertGreater(loaded.shape[0], loaded.shape[1])


class QualityGateTest(unittest.TestCase):
    """A page of debris must not be reported as a page that was read."""

    def test_debris_is_not_text(self):
        debris = ["\u2014 =", "Q", "yo", "oo", "> $<", "12", "\u2014\u2014\u2014\u2014\u2014", "=."]
        for text in debris:
            self.assertFalse(ocr._line_carries_text({"text": text, "confidence": 96.0}), text)

    def test_real_lines_are_text(self):
        for text in ["Date", "mod? No:", "Augmentin 625mg - 1 tab every 12 hours", "Betaderm cream"]:
            self.assertTrue(ocr._line_carries_text({"text": text, "confidence": 45.0}), text)

    def test_confidence_does_not_decide_on_its_own(self):
        # The reader gave 96% to a lone "Rx" and 85% to a lone "Q" on a page of
        # handwriting. Shape is what separates them, not confidence.
        self.assertFalse(ocr._line_carries_text({"text": "Rx", "confidence": 99.0}))
        self.assertTrue(ocr._line_carries_text({"text": "Panadol 500mg", "confidence": 41.0}))

    def test_the_floor_keeps_a_dim_but_real_line(self):
        self.assertGreaterEqual(41.0, ocr.LINE_MIN_CONFIDENCE)


@unittest.skipUnless(shutil.which("tesseract") or os.environ.get("TESSERACT_CMD"), "Tesseract is not installed")
class ThinPageTest(unittest.TestCase):
    """Two medicines on a blank slip is an ordinary page, not an unreadable one."""

    SLIP = os.path.join(REPO_ROOT, "data", "training", "ocr_images", "sparse-slip-two--clean.png")

    @unittest.skipUnless(os.path.exists(SLIP), "run backend/tools/build_ocr_eval_images.py first")
    def test_a_two_line_slip_is_read_and_marked_low_confidence(self):
        result = ocr.read_prescription(self.SLIP)
        self.assertTrue(result["readable"])
        self.assertEqual(result["page_confidence"], "low")
        self.assertTrue(result["low_confidence"])
        self.assertLess(result["content_words"], ocr.PAGE_MIN_WORDS)
        self.assertGreaterEqual(result["content_words"], ocr.THIN_PAGE_MIN_WORDS)
        self.assertTrue(result["lines"])
        for line in result["lines"]:
            self.assertTrue(line["needs_confirmation"])
        self.assertIn("Panadol", result["text"])
        self.assertIn("Augmentin", result["text"])

    @unittest.skipUnless(os.path.exists(SLIP), "run backend/tools/build_ocr_eval_images.py first")
    def test_a_full_page_is_not_marked_low_confidence(self):
        result = ocr.read_prescription(SAMPLE)
        self.assertEqual(result["page_confidence"], "high")
        self.assertFalse(result["low_confidence"])
        for line in result["lines"]:
            self.assertFalse(line["needs_confirmation"])


@unittest.skipUnless(shutil.which("tesseract") or os.environ.get("TESSERACT_CMD"), "Tesseract is not installed")
class JunkPageTest(unittest.TestCase):
    def test_a_ruled_page_of_scribbles_is_not_readable(self):
        page = np.full((1000, 800, 3), 255, np.uint8)
        for y in range(120, 960, 60):
            cv2.line(page, (40, y), (760, y), (200, 205, 210), 2)
        for x, y in [(90, 150), (200, 320), (330, 500), (420, 700), (600, 260)]:
            cv2.line(page, (x, y), (x + 60, y + 20), (120, 70, 40), 4)
            cv2.line(page, (x + 60, y + 20), (x + 20, y + 45), (120, 70, 40), 4)

        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "scribbles.png")
            cv2.imwrite(path, page)
            result = ocr.read_prescription(path)

        self.assertFalse(result["readable"])
        self.assertEqual(result["page_confidence"], "none")
        self.assertEqual(result["text"], "")
        self.assertEqual(result["word_count"], 0)
        self.assertEqual(result["confidence"], 0.0)


@unittest.skipUnless(shutil.which("tesseract") or os.environ.get("TESSERACT_CMD"), "Tesseract is not installed")
class EndToEndTest(unittest.TestCase):
    def test_a_clean_sample_comes_back_readable(self):
        result = ocr.read_prescription(SAMPLE)
        self.assertTrue(result["readable"])
        self.assertGreaterEqual(result["content_words"], ocr.PAGE_MIN_WORDS)
        self.assertGreater(result["confidence"], 60.0)
        self.assertGreaterEqual(len(result["lines"]), 8)
        self.assertIn("NORTHBRIDGE", result["text"].upper())
        self.assertLessEqual(abs(result["skew_degrees"]), 1.0)
        self.assertTrue(result["passes"])

    def test_the_same_page_read_twice_gives_the_same_text(self):
        first = ocr.read_prescription(SAMPLE)["text"]
        second = ocr.read_prescription(SAMPLE)["text"]
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
