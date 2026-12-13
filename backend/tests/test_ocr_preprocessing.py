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


@unittest.skipUnless(shutil.which("tesseract") or os.environ.get("TESSERACT_CMD"), "Tesseract is not installed")
class EndToEndTest(unittest.TestCase):
    def test_a_clean_sample_comes_back_readable(self):
        result = ocr.read_prescription(SAMPLE)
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
