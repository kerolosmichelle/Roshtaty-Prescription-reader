"""The corpus is what it claims to be: one seed, the same pages, licensed fonts."""

import json
import os
import sys
import tempfile
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVAL_DIR = os.path.join(REPO_ROOT, "evals")
if EVAL_DIR not in sys.path:
    sys.path.insert(0, EVAL_DIR)

import build_corpus  # noqa: E402


def build(directory, seed, formats, variants):
    return build_corpus.build(directory, build_corpus.DEFAULT_DB, seed, formats, variants,
                              quiet=True)


class FontsAreShippable(unittest.TestCase):
    """A font in the corpus has to be one we may redistribute."""

    def test_every_font_file_is_present(self):
        for key, font in build_corpus.FONTS.items():
            path = os.path.join(build_corpus.FONT_DIR, font["file"])
            self.assertTrue(os.path.exists(path), f"{key}: missing {font['file']}")

    def test_every_font_carries_its_licence(self):
        for key, font in build_corpus.FONTS.items():
            self.assertEqual(font["licence"], "OFL-1.1", key)
            path = os.path.join(build_corpus.FONT_DIR, font["licence_file"])
            self.assertTrue(os.path.exists(path), f"{key}: missing {font['licence_file']}")
            with open(path, encoding="utf-8") as handle:
                text = handle.read().upper()
            self.assertIn("SIL OPEN FONT LICENSE", text, key)
            self.assertNotIn("ALL RIGHTS RESERVED", text, key)

    def test_fonts_render(self):
        from PIL import ImageFont

        for key, font in build_corpus.FONTS.items():
            path = os.path.join(build_corpus.FONT_DIR, font["file"])
            loaded = ImageFont.truetype(path, 20)
            self.assertGreater(loaded.getlength("Augmentin 625mg"), 10, key)


class TheCorpusRepeats(unittest.TestCase):
    """The same seed has to give the same images, or a number cannot be traced."""

    def test_same_seed_same_images(self):
        formats = ["plain_paper"]
        variants = ["en_sans", "ar_naskh"]
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            left = build(first, 4242, formats, variants)
            right = build(second, 4242, formats, variants)
        self.assertEqual(
            [(image["id"], image["sha256"]) for image in left["images"]],
            [(image["id"], image["sha256"]) for image in right["images"]],
        )
        self.assertEqual(
            [image["items"] for image in left["images"]],
            [image["items"] for image in right["images"]],
        )

    def test_another_seed_changes_the_pages(self):
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            left = build(first, 1, ["plain_paper"], ["en_sans"])
            right = build(second, 2, ["plain_paper"], ["en_sans"])
        self.assertNotEqual(left["images"][0]["sha256"], right["images"][0]["sha256"])

    def test_one_image_per_format_and_variant_asked_for(self):
        formats = ["plain_paper", "pharmacy_note"]
        variants = ["en_sans", "ar_naskh"]
        with tempfile.TemporaryDirectory() as directory:
            manifest = build(directory, 7, formats, variants)
        seen = {(image["format"], image["variant"]) for image in manifest["images"]}
        self.assertEqual(seen, {(name, variant) for name in formats for variant in variants})

    def test_the_documented_sets_are_the_ones_that_build(self):
        self.assertEqual(len(build_corpus.FORMATS), 8)
        self.assertEqual(len(build_corpus.VARIANTS), 10)
        for variant in build_corpus.VARIANTS.values():
            self.assertIn(variant["font"], build_corpus.FONTS)


class TheGroundTruthHolds(unittest.TestCase):
    """Every printed line has to name a product the database actually has."""

    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.manifest = build(cls.directory.name, 99, ["clinic_pad"], ["en_sans", "ar_naskh"])

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def test_manifest_shape(self):
        for key in ("seed", "images", "image_count", "item_count", "fonts", "database_sha256"):
            self.assertIn(key, self.manifest)
        self.assertEqual(self.manifest["image_count"], len(self.manifest["images"]))
        self.assertEqual(
            self.manifest["item_count"],
            sum(len(image["items"]) for image in self.manifest["images"]),
        )

    def test_every_item_has_a_product_in_the_database(self):
        sys.path.insert(0, os.path.join(REPO_ROOT, "backend"))
        from services.rx import normalize

        import sqlite3

        connection = sqlite3.connect(build_corpus.DEFAULT_DB)
        known = {row[0] for row in connection.execute("SELECT id FROM rx_medicines")}
        connection.close()
        for image in self.manifest["images"]:
            for item in image["items"]:
                self.assertIn(item["product_id"], known, image["id"])
                self.assertEqual(item["brand_key"], " ".join(normalize.name_tokens(item["brand_name"])))
                self.assertTrue(item["rendered_text"].strip(), image["id"])

    def test_an_arabic_page_prints_arabic(self):
        image = next(image for image in self.manifest["images"] if image["variant"] == "ar_naskh")
        arabic = [item for item in image["items"] if item["language"] == "arabic"]
        self.assertTrue(arabic)
        for item in arabic:
            self.assertRegex(item["rendered_text"], r"[\u0600-\u06FF]")

    def test_repeated_lines_are_marked(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = build(directory, 5, ["clinic_pad"], ["messy_multi"])
        items = manifest["images"][0]["items"]
        repeats = [item for item in items if item["repeat_of"] is not None]
        self.assertTrue(repeats, "the messy variant is supposed to print a line twice")


class TheRepositorySamplesAreIncluded(unittest.TestCase):
    def test_sample_images_are_copied_with_ground_truth(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = build(directory, 3, ["repo_sample"], ["en_sans"])
            images = manifest["images"]
            self.assertEqual(len(images), len(build_corpus.REPO_SAMPLES))
            for image in images:
                self.assertEqual(image["source"], "repo")
                self.assertTrue(os.path.exists(os.path.join(directory, image["path"])))
                self.assertTrue(image["items"])
                for item in image["items"]:
                    self.assertTrue(item["rendered_text"])


if __name__ == "__main__":
    unittest.main()
