#!/usr/bin/env python3
"""Build the image corpus the benchmark measures the app against.

Every image is a prescription page drawn from real products in
data/roshtaty_medicines.db, in one of seven formats, in one of ten
font/language variants, with the degradations that format carries. Each image
comes with the ground truth: the product row behind every medicine line, so a
wrong reading can be named instead of guessed at.

The build is deterministic. One seed and one set of font files produce
byte-identical images, so two runs of the benchmark can be compared and a
number can be traced back to the page that produced it.

    python3 evals/build_corpus.py                       # the whole corpus
    python3 evals/build_corpus.py --seed 20261214
    python3 evals/build_corpus.py --formats pharmacy_note plain_paper
    python3 evals/build_corpus.py --variants en_hand_caveat ar_naskh

What is deliberately *not* here: real patients, real prescriptions, and real
handwriting. The handwriting variants are handwriting-style typefaces plus
per-line wobble, which is easier to read than a doctor's hand. See
evals/README.md for what that means for the numbers.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import re
import shutil
import sqlite3
import sys
import tempfile
from datetime import date, timedelta

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, features

EVAL_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(EVAL_DIR)
BACKEND_DIR = os.path.join(REPO_ROOT, "backend")
FONT_DIR = os.path.join(EVAL_DIR, "fonts")
CORPUS_DIR = os.path.join(EVAL_DIR, "corpus")
DEFAULT_DB = os.path.join(REPO_ROOT, "data", "roshtaty_medicines.db")
DEFAULT_SEED = 20261214

if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from services.rx import normalize  # noqa: E402

MAX_NAME_LENGTH = 30


# ---------------------------------------------------------------------------
# Fonts
# ---------------------------------------------------------------------------
# Every file is vendored in evals/fonts with the OFL text it ships under, so
# the corpus renders the same on a machine that has none of these families
# installed. The licence column is checked by tests/test_evals_corpus.py.

FONTS = {
    "serif": {
        "file": "latin-serif-librebaskerville.ttf",
        "family": "Libre Baskerville",
        "style": "serif",
        "script": "latin",
        "licence": "OFL-1.1",
        "licence_file": "LICENSE-librebaskerville.txt",
        "source": "https://github.com/google/fonts/tree/main/ofl/librebaskerville",
        "size": 30,
    },
    "sans": {
        "file": "latin-sans-opensans.ttf",
        "family": "Open Sans",
        "style": "sans",
        "script": "latin",
        "licence": "OFL-1.1",
        "licence_file": "LICENSE-opensans.txt",
        "source": "https://github.com/google/fonts/tree/main/ofl/opensans",
        "size": 31,
    },
    "mono": {
        "file": "latin-mono-jetbrainsmono.ttf",
        "family": "JetBrains Mono",
        "style": "monospace",
        "script": "latin",
        "licence": "OFL-1.1",
        "licence_file": "LICENSE-jetbrainsmono.txt",
        "source": "https://github.com/google/fonts/tree/main/ofl/jetbrainsmono",
        "size": 25,
    },
    "caveat": {
        "file": "latin-hand-caveat.ttf",
        "family": "Caveat",
        "style": "handwriting",
        "script": "latin",
        "licence": "OFL-1.1",
        "licence_file": "LICENSE-caveat.txt",
        "source": "https://github.com/google/fonts/tree/main/ofl/caveat",
        "size": 34,
    },
    "patrickhand": {
        "file": "latin-hand-patrickhand.ttf",
        "family": "Patrick Hand",
        "style": "handwriting",
        "script": "latin",
        "licence": "OFL-1.1",
        "licence_file": "LICENSE-patrickhand.txt",
        "source": "https://github.com/google/fonts/tree/main/ofl/patrickhand",
        "size": 31,
    },
    "naskh": {
        "file": "arabic-naskh-notonaskh.ttf",
        "family": "Noto Naskh Arabic",
        "style": "naskh",
        "script": "arabic",
        "licence": "OFL-1.1",
        "licence_file": "LICENSE-notonaskharabic.txt",
        "source": "https://github.com/google/fonts/tree/main/ofl/notonaskharabic",
        "size": 31,
    },
    "ruqaa": {
        "file": "arabic-ruqaa-arefruqaa.ttf",
        "family": "Aref Ruqaa",
        "style": "ruqaa",
        "script": "arabic",
        "licence": "OFL-1.1",
        "licence_file": "LICENSE-arefruqaa.txt",
        "source": "https://github.com/google/fonts/tree/main/ofl/arefruqaa",
        "size": 32,
    },
    "gulzar": {
        "file": "arabic-hand-gulzar.ttf",
        "family": "Gulzar",
        "style": "nastaliq-handwriting",
        "script": "arabic",
        "licence": "OFL-1.1",
        "licence_file": "LICENSE-gulzar.txt",
        "source": "https://github.com/google/fonts/tree/main/ofl/gulzar",
        "size": 38,
    },
}


# ---------------------------------------------------------------------------
# Variants: which face and which language a page is written in
# ---------------------------------------------------------------------------

VARIANTS = {
    "en_serif": {"font": "serif", "script": "latin", "ink": "print"},
    "en_sans": {"font": "sans", "script": "latin", "ink": "print"},
    "en_mono": {"font": "mono", "script": "latin", "ink": "print"},
    "en_hand_caveat": {"font": "caveat", "script": "latin", "ink": "hand"},
    "en_hand_patrick": {"font": "patrickhand", "script": "latin", "ink": "hand"},
    "ar_naskh": {"font": "naskh", "script": "arabic", "ink": "print"},
    "ar_ruqaa": {"font": "ruqaa", "script": "arabic", "ink": "print"},
    "ar_hand_gulzar": {"font": "gulzar", "script": "arabic", "ink": "hand"},
    "mixed_ar_en": {"font": "sans", "script": "mixed", "ink": "print", "scribble": True},
    "messy_multi": {
        "font": "sans",
        "script": "latin",
        "ink": "print",
        "messy": True,
        "scribble": True,
    },
}

FORMATS = (
    "hospital_letterhead",
    "clinic_pad",
    "plain_paper",
    "pharmacy_note",
    "digital_printout",
    "angled_desk_photo",
    "handheld_photo",
    "repo_sample",
)

FORMAT_DESCRIPTION = {
    "hospital_letterhead": "hospital letterhead with a footer block, flat scan",
    "clinic_pad": "clinic pad with printed header and footer, flat scan",
    "plain_paper": "plain sheet, no header or footer, flat scan",
    "pharmacy_note": "small pharmacy counter slip",
    "digital_printout": "digital printout, monospace, tight leading",
    "angled_desk_photo": "letterhead page photographed at an angle on a desk",
    "handheld_photo": "clinic pad photographed by hand, finger on the paper",
    "repo_sample": "the two sample prescriptions the demo button shows",
}

# ---------------------------------------------------------------------------
# The repository's own sample images
# ---------------------------------------------------------------------------
# These are the two pictures behind the "try a sample" button, drawn by
# backend/tools/create_samples.py. They are copied in, not generated, so their
# ground truth is written by hand: the brand the line names, and the row in the
# database that carries the same active ingredient (used only for the
# interaction check, since several of these names have no row of their own).

REPO_SAMPLES = [
    {
        "id": "repo_sample--sample-prescription",
        "source": "frontend/assets/sample-prescription.png",
        "lines": [
            ("Augmentin 625mg - 1 tab every 12 hours - for 7 days", "Augmentin", "625MG",
             "tablet", 431, "the database has Augmentin 1GM, not 625MG"),
            ("Panadol 500mg - 2 tabs every 8 hours - for 3 days", "Panadol", "500MG",
             "tablet", 42, "the database row is Panadol Advance"),
            ("Omeprazole 20mg - 1 cap before breakfast - for 14 days", "Omeprazole", "20MG",
             "capsule", 1069, "the database has only a 40MG vial"),
            ("Vitamin D3 1000IU - 1 tab daily - for 30 days", "Vitamin D3", "1000IU",
             "tablet", None, "no such product in the database"),
        ],
    },
    {
        "id": "repo_sample--sample-prescription-2",
        "source": "frontend/assets/sample-prescription-2.png",
        "lines": [
            ("Zithromax 200mg - 5ml once daily - for 5 days", "Zithromax", "200MG",
             "suspension", 619, "the row is the 200MG/5ML suspension"),
            ("Ventolin inhaler 100mcg - 2 puffs every 6 hours - as needed", "Ventolin", "100MCG",
             "inhaler", 2207, "the database has no Ventolin inhaler"),
            ("Cetirizine 10mg - 1 tab at bedtime - for 10 days", "Cetirizine", "10MG",
             "tablet", 1994, "the database has only a 1% syrup"),
        ],
    },
]


# ---------------------------------------------------------------------------
# The medicine lines
# ---------------------------------------------------------------------------
# A line carries the brand, the strength the row records, a dosage form word,
# a dose and a duration, the way an Egyptian prescription carries them.

FORM_WORDS = {
    "tablet": ("tab", "tabs", "TAB"),
    "capsule": ("cap", "caps", "CAP"),
    "syrup": ("syr", "syrup"),
    "suspension": ("susp", "suspension"),
    "sachet": ("sachet", "sachets"),
    "cream": ("cream", "crm"),
    "ointment": ("oint", "ointment"),
    "gel": ("gel",),
    "drops": ("drops", "drop"),
    "inhaler": ("inhaler",),
    "suppository": ("supp", "suppository"),
    "spray": ("spray",),
    "solution": ("sol", "solution"),
    "lotion": ("lotion",),
    "patch": ("patch",),
}

# How often each form shows up in an outpatient prescription.
FORM_WEIGHTS = {
    "tablet": 34,
    "capsule": 18,
    "syrup": 8,
    "suspension": 8,
    "sachet": 6,
    "drops": 7,
    "cream": 6,
    "ointment": 4,
    "inhaler": 3,
    "suppository": 3,
    "spray": 2,
    "solution": 2,
    "lotion": 1,
    "patch": 1,
}

FORM_WORDS_AR = {
    "tablet": "أقراص",
    "capsule": "كبسولات",
    "syrup": "شراب",
    "suspension": "معلق",
    "sachet": "أكياس",
    "cream": "كريم",
    "ointment": "مرهم",
    "gel": "جل",
    "drops": "قطرة",
    "inhaler": "بخاخ",
    "suppository": "لبوس",
    "spray": "بخاخ",
    "solution": "محلول",
    "lotion": "لوشن",
    "patch": "لاصقة",
}

DOSE_PHRASES = {
    "tablet": ["1 tab every 12 hours", "1 tab every 8 hours", "2 tabs daily",
               "1 tab at bedtime", "1 tab once daily", "1-0-1 after meals"],
    "capsule": ["1 cap every 12 hours", "1 cap daily", "2 caps at night",
                "1 cap twice daily"],
    "syrup": ["5 ml three times daily", "10 ml twice daily", "5 ml at bedtime"],
    "suspension": ["5 ml every 8 hours", "2.5 ml twice daily", "5 ml once daily"],
    "sachet": ["1 sachet daily", "1 sachet twice daily"],
    "drops": ["2 drops every 6 hours", "1 drop twice daily"],
    "cream": ["apply twice daily", "apply thinly at night"],
    "ointment": ["apply twice daily", "apply to the area at night"],
    "gel": ["apply twice daily"],
    "inhaler": ["2 puffs every 6 hours as needed", "1 puff twice daily"],
    "suppository": ["1 at night", "1 daily"],
    "spray": ["2 sprays twice daily"],
    "solution": ["5 ml twice daily"],
    "lotion": ["apply twice daily"],
    "patch": ["1 patch daily"],
}

DOSE_PHRASES_AR = {
    "tablet": ["قرص كل 12 ساعة", "قرص مرتين يوميا", "قرص عند اللزوم"],
    "capsule": ["كبسولة كل 12 ساعة", "كبسولة مرة يوميا"],
    "syrup": ["5 مل ثلاث مرات يوميا", "10 مل مرتين يوميا"],
    "suspension": ["5 مل كل 8 ساعات", "2.5 مل مرتين يوميا"],
    "sachet": ["كيس مرة يوميا", "كيس مرتين يوميا"],
    "drops": ["قطرتين كل 6 ساعات"],
    "cream": ["دهان مرتين يوميا"],
    "ointment": ["دهان ليلا"],
    "gel": ["دهان مرتين يوميا"],
    "inhaler": ["بختين كل 6 ساعات"],
    "suppository": ["لبوسة ليلا"],
    "spray": ["بختين مرتين يوميا"],
    "solution": ["5 مل مرتين يوميا"],
    "lotion": ["دهان مرتين يوميا"],
    "patch": ["لاصقة يوميا"],
}

DURATIONS = ["3 days", "5 days", "7 days", "10 days", "14 days", "30 days"]
DURATIONS_AR = ["3 أيام", "5 أيام", "7 أيام", "10 أيام", "أسبوعين", "شهر"]

HAND_INKS = [(24, 40, 122), (18, 34, 96), (34, 30, 30), (12, 60, 70)]
PRINT_INKS = [(22, 26, 30), (30, 34, 40), (40, 44, 48), (18, 20, 24)]
PAPERS = [(255, 255, 255), (252, 251, 246), (250, 248, 240), (248, 246, 238)]


def load_pool(db_path: str) -> list[dict]:
    """The products a line can be built from, with their ingredients.

    Only community rows that have an ingredient list: a line has to have one
    right answer, and the interaction check has to be able to run on it, or the
    page measures the database instead of the reader.
    """
    connection = sqlite3.connect("file:" + os.path.abspath(db_path) + "?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    ingredients: dict[int, list[dict]] = {}
    for row in connection.execute(
        """
        SELECT mi.medicine_id AS medicine_id, i.id AS ingredient_id, i.name AS name,
               i.drug_class AS drug_class
        FROM rx_medicine_ingredients mi
        JOIN rx_ingredients i ON i.id = mi.ingredient_id
        ORDER BY mi.medicine_id, i.id
        """
    ):
        ingredients.setdefault(row["medicine_id"], []).append(
            {"id": row["ingredient_id"], "name": row["name"],
             "drug_class": (row["drug_class"] or "").strip()}
        )

    pool: list[dict] = []
    for row in connection.execute(
        """
        SELECT m.id AS product_id, m.brand_name AS name, m.brand_name_ar AS name_ar,
               m.strength_text AS strength, f.code AS form_code
        FROM rx_medicines m
        JOIN rx_dosage_forms f ON f.id = m.form_id
        ORDER BY m.id
        """
    ):
        item = {
            "tier": "community",
            "product_id": row["product_id"],
            "name": (row["name"] or "").strip(),
            "name_ar": (row["name_ar"] or "").strip(),
            "strength": (row["strength"] or "").strip() or None,
            "form_code": row["form_code"],
            "ingredients": ingredients.get(row["product_id"], []),
        }
        item["form_family"] = normalize.form_family(item["form_code"])
        if not usable_product(item):
            continue
        item["brand_key"] = " ".join(normalize.name_tokens(item["name"]))
        item["name_ar"] = clean_arabic_name(item["name_ar"])
        pool.append(item)
    connection.close()
    return pool


def usable_product(item: dict) -> bool:
    """A row whose name a prescription line could actually carry.

    The same filter as backend/tools/build_ocr_eval_set.py: registry strings
    such as "0.18 % w/v SODIUM CHLORIDE & 10% w/v glucose BP 2017" are real
    products but not brand names, and a line built from one has no single
    right answer.
    """
    name = item["name"]
    if len(name) < 4 or len(name) > MAX_NAME_LENGTH or not name[0].isalpha():
        return False
    if "%" in name or "w/v" in name.lower() or "v/v" in name.lower():
        return False
    if not item["ingredients"]:
        return False
    if item["form_family"] not in FORM_WORDS:
        return False
    tokens = normalize.name_tokens(name)
    if not tokens or not any(len(token) >= 4 and token.isalpha() for token in tokens):
        return False
    return True


def clean_arabic_name(name: str) -> str:
    """The Arabic brand name as it would be written on the page, or ""."""
    name = name.replace("/", " ").strip()
    name = re.sub(r"\s+", " ", name)
    if len(name) < 4 or len(name) > 26:
        return ""
    if re.search(r"[A-Za-z]", name):
        return ""
    if not re.search(r"[\u0600-\u06FF]{3,}", name):
        return ""
    return name


def build_pair_bank(pool: list[dict], db_path: str) -> list[tuple[dict, dict, str]]:
    """Product pairs the database says interact, so the pages have real conflicts."""
    connection = sqlite3.connect("file:" + os.path.abspath(db_path) + "?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    by_ingredient: dict[int, list[dict]] = {}
    for item in pool:
        for ingredient in item["ingredients"]:
            by_ingredient.setdefault(ingredient["id"], []).append(item)

    bank: list[tuple[dict, dict, str]] = []
    seen: set[tuple[int, int]] = set()
    for row in connection.execute(
        """
        SELECT 'label_avoid' AS rule, label_ingredient_id, named_ingredient_id FROM rx_pairs_avoid
        UNION ALL
        SELECT 'label_caution' AS rule, label_ingredient_id, named_ingredient_id FROM rx_pairs_caution
        ORDER BY rule, label_ingredient_id, named_ingredient_id
        """
    ):
        left = by_ingredient.get(row["label_ingredient_id"], [])
        right = by_ingredient.get(row["named_ingredient_id"], [])
        if not left or not right:
            continue
        a, b = left[0], right[0]
        if a["product_id"] == b["product_id"]:
            continue
        key = tuple(sorted((a["product_id"], b["product_id"])))
        if key in seen:
            continue
        seen.add(key)
        bank.append((a, b, row["rule"]))
    connection.close()
    return bank


def weight_forms(pool: list[dict]) -> list[dict]:
    """The pool repeated in proportion to how often each form is prescribed."""
    weighted: list[dict] = []
    for item in pool:
        weighted.extend([item] * FORM_WEIGHTS.get(item["form_family"], 1))
    return weighted


def strength_text(item: dict, rng: random.Random) -> str:
    """The strength as a page would show it ('500MG' -> '500mg', '5ML' -> '5ml')."""
    strength = item["strength"] or ""
    if not strength:
        return ""
    match = re.match(r"^(\d+(?:[.,]\d+)?)\s*([A-Za-z%/]+)", strength)
    if not match:
        return ""
    number, unit = match.groups()
    if "/" in unit or unit.upper() == "%":
        return strength.lower()
    unit = unit.lower()
    return f"{number}{unit}"


def arabic_strength(strength: str) -> str:
    """A strength written in Arabic: 500mg -> 500 مجم, 5ml -> 5 مل."""
    combination = re.match(r"^(\d+(?:[.,]\d+)?)mg/(\d+(?:[.,]\d+)?)(ml|mg)?$", strength, re.I)
    if combination:
        first, second, liquid = combination.groups()
        return f"{first}/{second} {'مل' if liquid else 'مجم'}"
    match = re.match(r"^(\d+(?:[.,]\d+)?)(.*)$", strength)
    if not match:
        return strength
    number, unit = match.groups()
    unit = unit.lower()
    if unit.startswith("mg") and "/" not in unit:
        return f"{number} مجم"
    if unit.startswith("ml") and "/" not in unit:
        return f"{number} مل"
    if unit == "%":
        return f"{number}%"
    if unit.startswith("iu"):
        return f"{number} وحدة"
    return f"{number}{unit}"


def make_line(item: dict, rng: random.Random, script: str, mess: dict) -> dict:
    """One medicine line: what it says, and what the truth is."""
    family = item["form_family"]
    strength = strength_text(item, rng)
    unclear = bool(mess.get("unclear_strength")) and rng.random() < 0.35

    if script == "arabic" and item["name_ar"]:
        name = item["name_ar"]
        form = FORM_WORDS_AR.get(family, "")
        dose = rng.choice(DOSE_PHRASES_AR.get(family, ["مرة يوميا"]))
        parts = [name]
        if unclear:
            parts.append("؟ مجم")
        elif strength:
            parts.append(arabic_strength(strength))
        if form:
            parts.append(form)
        line = " ".join(parts) + " - " + dose
        if rng.random() < 0.7:
            line += " لمدة " + rng.choice(DURATIONS_AR)
        return {"text": line, "strength": strength, "unclear": unclear,
                "language": "arabic", "brand": name}

    name = item["name"]
    form = rng.choice(FORM_WORDS.get(family, ("tab",)))
    dose = rng.choice(DOSE_PHRASES.get(family, ["1 daily"]))
    text = name
    if strength and not unclear:
        text += f" {strength}"
    elif unclear:
        text += " ?mg"
    text += f" {form} - {dose}"
    if rng.random() < 0.65:
        text += " for " + rng.choice(DURATIONS)
    if rng.random() < 0.25:
        text += f" ({rng.choice([10, 14, 20, 21, 24, 30, 60])})"
    return {"text": text, "strength": strength, "unclear": unclear,
            "language": "latin", "brand": name}


def make_items(
    rng: random.Random,
    pool: list[dict],
    weighted: list[dict],
    pair_bank: list[tuple[dict, dict, str]],
    script: str,
    mess: dict,
) -> list[dict]:
    """The medicine lines on one page, in the order they are written."""
    count = rng.choice([3, 4, 4, 5, 5, 6]) if not mess.get("dense") else rng.choice([5, 6, 6])
    chosen: list[dict] = []

    if pair_bank and rng.random() < 0.45:
        left, right, _rule = pair_bank[rng.randrange(len(pair_bank))]
        chosen.extend([left, right])

    guard = 0
    while len(chosen) < count and guard < 400:
        guard += 1
        item = weighted[rng.randrange(len(weighted))]
        if script == "arabic" and not item["name_ar"]:
            continue
        if item["product_id"] in {existing["product_id"] for existing in chosen}:
            continue
        chosen.append(item)

    if mess.get("repeat") and chosen:
        chosen.insert(rng.randrange(len(chosen)), chosen[rng.randrange(len(chosen))])

    items: list[dict] = []
    seen_ids: dict[int, int] = {}
    for position, item in enumerate(chosen):
        item_script = script
        if script == "mixed":
            item_script = "arabic" if (item["name_ar"] and rng.random() < 0.45) else "latin"
        line = make_line(item, rng, item_script, mess)
        repeat_of = None
        if item["product_id"] in seen_ids:
            repeat_of = seen_ids[item["product_id"]]
        else:
            seen_ids[item["product_id"]] = position
        items.append(
            {
                "item_id": f"i{position}",
                "rendered_text": line["text"],
                "language": line["language"],
                "tier": item["tier"],
                "product_id": item["product_id"],
                "brand_name": item["name"],
                "brand_key": item["brand_key"],
                "form_code": item["form_code"],
                "form_family": item["form_family"],
                "strength": line["strength"],
                "strength_unclear": line["unclear"],
                "repeat_of": repeat_of,
                "scribbled": False,
            }
        )

    if mess.get("scribble"):
        scribbled = [item for item in items if item["strength"] and not item["strength_unclear"]]
        if scribbled:
            target = rng.choice(scribbled)
            target["scribbled"] = True
    return items


# ---------------------------------------------------------------------------
# Page layouts
# ---------------------------------------------------------------------------

LETTERHEAD = {
    "hospital": [
        ("CAIRO UNIVERSITY HOSPITALS", "Department of Internal Medicine"),
        ("AL SHIFA SPECIALIST HOSPITAL", "Cardiology and Chest Department"),
        ("NILE MEDICAL CENTRE", "Outpatient Clinic - Hepatology"),
    ],
    "doctor": [
        ("Dr. Hala Mostafa, MD", "Consultant Internal Medicine"),
        ("Dr. Tarek El Sayed, MD", "Consultant Cardiologist"),
        ("Dr. Nourhan Adel, MD", "Specialist Pediatrics"),
    ],
    "address": [
        "18 El Kasr El Aini Street, Cairo  |  Tel: 02 2364 4411",
        "42 Giza Square, Giza  |  Tel: 02 3571 9920",
        "7 Ahmed Orabi Street, Mohandessin  |  Tel: 02 3345 7712",
    ],
    "footer": [
        "Emergency: 02 2364 4400  |  www.cuhospital.example  |  License 4471",
        "Pharmacy: 02 3571 9921  |  www.alshifa.example  |  License 2098",
        "Fax: 02 3345 7713  |  clinic@nilemedical.example  |  License 8830",
    ],
    "patients": ["Omar Khaled", "Mariam Fouad", "Youssef Ibrahim", "Salma Adel",
                 "Ahmed Nabil", "Nada Sherif", "Karim Wagih", "Hana Mostafa"],
}

ARABIC_LETTERHEAD = [
    ("مستشفى القصر العيني الجامعي", "قسم الباطنة العامة"),
    ("مستشفى الشفاء التخصصي", "قسم القلب والصدر"),
    ("مركز النيل الطبي", "العيادة الخارجية"),
]

ARABIC_PATIENTS = ["عمر خالد", "مريم فؤاد", "يوسف إبراهيم", "سلمى عادل",
                   "أحمد نبيل", "ندى شريف", "كريم وجيه", "هنا مصطفى"]

ARABIC_MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو",
                 "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]

ARABIC_DOCTOR = [
    ("د. هالة مصطفى", "أخصائي الباطنة العامة"),
    ("د. طارق السيد", "أخصائي القلب"),
    ("د. نورهان عادل", "أخصائي الأطفال"),
]

ARABIC_ADDRESS = [
    "18 شارع قصر العيني، القاهرة  |  ت: 02 2364 4411",
    "42 ميدان الجيزة، الجيزة  |  ت: 02 3571 9920",
    "7 شارع أحمد عرابي، المهندسين  |  ت: 02 3345 7712",
]


def pick(rng: random.Random, sequence):
    return sequence[rng.randrange(len(sequence))]


class Page:
    """One prescription page, drawn with one variant's face, ink and spacing.

    A page is either left to right or right to left. The layouts below ask the
    page which side is its start, so one set of geometry draws both an English
    clinic pad and an Arabic one.
    """

    def __init__(self, size, variant, font_key, paper, ink, rng):
        self.width, self.height = size
        self.paper = paper
        self.image = Image.new("RGB", size, paper)
        self.draw = ImageDraw.Draw(self.image)
        self.rng = rng
        self.variant = variant
        self.rtl = variant["script"] == "arabic"
        self.font_key = font_key
        # The printed furniture of the page (letterhead, labels, footer) is set
        # in the page's own script, not in the face the medicines are written in.
        self.body_key = "naskh" if self.rtl else "sans"
        self.ink = ink
        self.muted = tuple(min(255, channel + 92) for channel in ink)
        self.rule_color = tuple(min(255, channel + 150) for channel in ink)
        self.size = FONTS[font_key]["size"]
        self._fonts: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}

    # -- fonts and text ---------------------------------------------------

    def font(self, key: str | None = None, size: int | None = None) -> ImageFont.FreeTypeFont:
        key = key or self.font_key
        size = size or self.size
        cache_key = (key, size)
        if cache_key not in self._fonts:
            path = os.path.join(FONT_DIR, FONTS[key]["file"])
            self._fonts[cache_key] = ImageFont.truetype(path, size)
        return self._fonts[cache_key]

    def text(self, xy, text, key=None, size=None, fill=None, anchor=None):
        key = key or self.font_key
        kwargs = {"anchor": anchor} if anchor else {}
        if FONTS[key]["script"] == "arabic":
            kwargs.update({"direction": "rtl", "language": "ar"})
        self.draw.text(xy, text, font=self.font(key, size), fill=fill or self.ink, **kwargs)

    def start(self, margin: int) -> tuple[int, str]:
        """The side a line begins on, and the anchor that puts text there."""
        return (self.width - margin, "ra") if self.rtl else (margin, "la")

    def end(self, margin: int) -> tuple[int, str]:
        """The opposite side: the one a date, an age or a signature sits on."""
        return (margin, "la") if self.rtl else (self.width - margin, "ra")

    def at(self, side, margin, y, text, key=None, size=None, fill=None):
        x, anchor = side(margin)
        self.text((x, y), text, key=key, size=size, fill=fill, anchor=anchor)

    def rule(self, y: int, margin: int, width: int = 2):
        self.draw.line([margin, y, self.width - margin, y], fill=self.rule_color, width=width)

    # -- the medicine lines ----------------------------------------------

    def hand_offsets(self) -> tuple[int, int, float]:
        """Wobble for a handwriting line: baseline drift and a small tilt."""
        if self.variant.get("ink") != "hand":
            return 0, 0, 0.0
        return (
            self.rng.randint(-4, 4),
            self.rng.randint(-2, 2),
            self.rng.uniform(-0.6, 0.6),
        )

    def item_block(self, items, margin, y, gap_factor):
        """Draw the numbered medicine lines. Returns the y after the last line."""
        gap = int(self.size * gap_factor)
        for position, item in enumerate(items, start=1):
            drift_y, drift_x, tilt = self.hand_offsets()
            arabic = item["language"] == "arabic"
            key = self.font_key
            if arabic and FONTS[key]["script"] != "arabic":
                key = "naskh"
            line_y = y + drift_y
            label = f"{position}."
            if arabic:
                number_x = self.width - margin
                self.text((number_x - 34 + drift_x, line_y), item["rendered_text"],
                          key=key, anchor="ra")
                self.text((number_x + drift_x, line_y), label, key=self.body_key,
                          size=int(self.size * 0.8), fill=self.muted, anchor="ra")
            else:
                self.text((margin + 34 + drift_x, line_y), item["rendered_text"], key=key)
                self.text((margin + drift_x, line_y), label, key=self.body_key,
                          size=int(self.size * 0.8), fill=self.muted)
            if item["scribbled"]:
                self.scribble(item, margin, line_y, key, arabic)
            if abs(tilt) > 0.15:
                self.tilt_line(line_y, margin, tilt)
            y += gap
        return y

    def tilt_line(self, line_y, margin, tilt):
        """Rotate a strip of the page slightly, the way a hand-written line leans."""
        band_top = max(0, line_y - 6)
        band_bottom = min(self.height, line_y + self.size + 8)
        if band_bottom - band_top < 12:
            return
        strip = self.image.crop((margin, band_top, self.width - margin, band_bottom))
        rotated = strip.rotate(tilt, resample=Image.BICUBIC, expand=False,
                               fillcolor=self.paper)
        self.image.paste(rotated, (margin, band_top))
        self.draw = ImageDraw.Draw(self.image)

    def scribble(self, item, margin, line_y, key, arabic):
        """Cross a strength out and write the corrected one above it."""
        corrected = item["strength"] or ""
        if not corrected:
            return
        match = re.search(r"\d+(?:[.,]\d+)?\s*(?:mg|ml|g|mcg|iu|%|مجم)",
                          item["rendered_text"], re.I)
        if not match:
            return
        font = self.font(key)
        prefix = item["rendered_text"][: match.start()]
        if arabic:
            width = font.getlength(prefix, direction="rtl")
            x = self.width - margin - 34 - width
        else:
            width = font.getlength(prefix)
            x = margin + 34 + width
        struck = int(font.getlength(match.group(0)))
        for offset in (-2, 0, 2):
            self.draw.line(
                [(x - 2, line_y + self.size * 0.62 + offset),
                 (x + struck + 4, line_y + self.size * 0.52 + offset)],
                fill=self.ink, width=2,
            )
        self.text((x, line_y - self.size * 0.8), corrected, key=key,
                  size=int(self.size * 0.92))

    def finish(self) -> Image.Image:
        return self.image


ARABIC_FOOTER = [
    "طوارئ: 02 2364 4400  |  رخصة 4471",
    "صيدلية: 02 3571 9921  |  رخصة 2098",
    "فاكس: 02 3345 7713  |  رخصة 8830",
]

LATIN_WORDS = {
    "date": "Date", "rx_no": "Rx No", "patient": "Patient", "age": "Age",
    "rx": "Rx", "signature": "Doctor's signature", "advice": "Advice",
    "stamp": "Stamp", "signature_short": "Signature",
}
ARABIC_WORDS = {
    "date": "التاريخ", "rx_no": "رقم", "patient": "المريض", "age": "السن",
    "rx": "روشتة", "signature": "توقيع الطبيب", "advice": "النصائح",
    "stamp": "الختم", "signature_short": "التوقيع",
}


def header_content(page: Page, rng: random.Random) -> dict:
    """The letterhead, doctor, patient and footer strings for one page."""
    if page.rtl:
        clinic, department = pick(rng, ARABIC_LETTERHEAD)
        doctor, title = pick(rng, ARABIC_DOCTOR)
        return {
            "clinic": clinic,
            "department": department,
            "address": pick(rng, ARABIC_ADDRESS),
            "doctor": doctor,
            "title": title,
            "footer": pick(rng, ARABIC_FOOTER),
            "patient": pick(rng, ARABIC_PATIENTS),
            "age": rng.randint(3, 74),
            "date": rng_day_ar(rng),
            "rx_no": rng.randint(10000, 99999),
            "words": ARABIC_WORDS,
        }
    clinic, department = pick(rng, LETTERHEAD["hospital"])
    doctor, title = pick(rng, LETTERHEAD["doctor"])
    return {
        "clinic": clinic,
        "department": department,
        "address": pick(rng, LETTERHEAD["address"]),
        "doctor": doctor,
        "title": title,
        "footer": pick(rng, LETTERHEAD["footer"]),
        "patient": pick(rng, LETTERHEAD["patients"]),
        "age": rng.randint(3, 74),
        "date": rng_day(rng),
        "rx_no": rng.randint(10000, 99999),
        "words": LATIN_WORDS,
    }


def page_hospital_letterhead(rng, variant, items, font_key, paper, ink):
    page = Page((1240, 1754), variant, font_key, paper, ink, rng)
    head = header_content(page, rng)
    words = head["words"]
    margin = 72

    page.draw.rectangle([0, 0, page.width, 10], fill=(20, 96, 110))
    page.at(page.start, margin, 52, head["clinic"], key=page.body_key, size=38)
    page.at(page.start, margin, 102, head["department"], key=page.body_key,
            size=21, fill=page.muted)
    page.at(page.start, margin, 132, head["address"], key=page.body_key,
            size=19, fill=page.muted)
    page.rule(176, margin)
    page.at(page.start, margin, 194, head["doctor"], key=page.body_key, size=26)
    page.at(page.start, margin, 228, head["title"], key=page.body_key, size=19,
            fill=page.muted)
    page.rule(264, margin)

    page.at(page.start, margin, 282, f"{words['date']}: {head['date']}",
            key=page.body_key, size=20)
    page.at(page.end, margin, 282, f"{words['rx_no']}: {head['rx_no']}",
            key=page.body_key, size=20, fill=page.muted)
    page.at(page.start, margin, 314, f"{words['patient']}: {head['patient']}",
            key=page.body_key, size=22)
    page.at(page.end, margin, 314, f"{words['age']}: {head['age']}",
            key=page.body_key, size=22)
    page.rule(352, margin)

    page.at(page.start, margin, 372, words["rx"], key="serif" if not page.rtl else "naskh",
            size=52, fill=(20, 96, 110))
    y = page.item_block(items, margin, 462, rng.uniform(1.45, 1.8))

    page.rule(y + 26, margin)
    page.at(page.start, margin, y + 44, words["advice"], key=page.body_key, size=20)
    advice = ("اشرب سوائل كافية. راجع العيادة بعد أسبوع إذا استمرت الأعراض."
              if page.rtl else
              "Drink plenty of water. Review in one week if symptoms persist.")
    page.at(page.start, margin, y + 74, advice, key=page.body_key, size=18, fill=page.muted)

    page.draw.line([780, 1620, page.width - 72, 1620], fill=ink, width=2)
    page.at(page.end, margin, 1632, words["signature"], key=page.body_key, size=16,
            fill=page.muted)
    page.rule(1680, margin)
    page.at(page.start, margin, 1696, head["footer"], key=page.body_key, size=15,
            fill=page.muted)
    return page.finish()


def page_clinic_pad(rng, variant, items, font_key, paper, ink):
    page = Page((1240, 1754), variant, font_key, paper, ink, rng)
    head = header_content(page, rng)
    words = head["words"]
    margin = 70

    page.draw.rectangle([0, 0, page.width, 14], fill=(12, 118, 110))
    page.at(page.start, margin, 46, head["clinic"], key=page.body_key, size=32)
    page.at(page.start, margin, 92, head["department"], key=page.body_key, size=19,
            fill=page.muted)
    page.at(page.start, margin, 120, head["address"], key=page.body_key, size=18,
            fill=page.muted)
    page.rule(160, margin)
    page.at(page.start, margin, 178, f"{words['patient']}: {head['patient']}",
            key=page.body_key, size=21)
    page.at(page.start, margin, 212,
            f"{words['age']}: {head['age']}     {words['date']}: {head['date']}",
            key=page.body_key, size=21)
    page.rule(250, margin)
    page.at(page.start, margin, 262, words["rx"], key="serif" if not page.rtl else "naskh",
            size=44, fill=(12, 118, 110))
    y = page.item_block(items, margin, 340, rng.uniform(1.5, 1.85))
    page.rule(1640, margin)
    note = ("ورقة العيادة - لا تصح بدون ختم العيادة" if page.rtl
            else "Clinic pad - not valid without the clinic stamp")
    page.at(page.start, margin, 1654, note, key=page.body_key, size=15, fill=page.muted)
    page.at(page.start, margin, 1682, f"{words['stamp']}:", key=page.body_key, size=15,
            fill=page.muted)
    page.draw.rectangle([140, 1676, 320, 1730], outline=page.rule_color, width=2)
    return page.finish()


def page_plain_paper(rng, variant, items, font_key, paper, ink):
    page = Page((1240, 1754), variant, font_key, paper, ink, rng)
    head = header_content(page, rng)
    words = head["words"]
    margin = 90
    page.at(page.end, margin, 92, head["date"], key=page.body_key, size=20, fill=page.muted)
    page.at(page.start, margin, 90, words["rx"], key="serif" if not page.rtl else "naskh",
            size=46)
    y = page.item_block(items, margin, 176, rng.uniform(1.6, 2.0))
    page.draw.line([720, 1600, page.width - 90, 1600], fill=ink, width=2)
    page.at(page.end, margin, 1612, words["signature_short"], key=page.body_key, size=15,
            fill=page.muted)
    return page.finish()


def page_pharmacy_note(rng, variant, items, font_key, paper, ink):
    page = Page((900, 1300), variant, font_key, paper, ink, rng)
    head = header_content(page, rng)
    words = head["words"]
    margin = 40
    page.draw.rectangle([0, 0, page.width, 8], fill=(120, 30, 40))
    name = "صيدلية النور" if page.rtl else "AL NOOR PHARMACY"
    note = ("نسخة الصيدلية - تحفظ في ملف المريض" if page.rtl
            else "Counter copy - keep for the patient file")
    page.at(page.start, margin, 30, name, key=page.body_key, size=27)
    page.at(page.start, margin, 66, note, key=page.body_key, size=16, fill=page.muted)
    page.rule(98, margin)
    page.at(page.start, margin, 112, f"{words['patient']}: {head['patient']}",
            key=page.body_key, size=19)
    page.at(page.start, margin, 142, f"{words['date']}: {head['date']}",
            key=page.body_key, size=19)
    page.rule(176, margin)
    y = page.item_block(items, margin, 214, rng.uniform(1.5, 1.8))
    page.at(page.start, margin, y + 30, f"{words['stamp']}:", key=page.body_key, size=16,
            fill=page.muted)
    page.rule(1240, margin)
    tail = ("السعر يشمل أجر الصيدلي. لا يوجد استرجاع للأصناف المفتوحة." if page.rtl
            else "Price includes the pharmacist's fee. No returns on opened packs.")
    page.at(page.start, margin, 1252, tail, key=page.body_key, size=13, fill=page.muted)
    return page.finish()


def page_digital_printout(rng, variant, items, font_key, paper, ink):
    page = Page((1240, 1754), variant, "mono", paper, ink, rng)
    head = header_content(page, rng)
    words = head["words"]
    margin = 60
    body_key = page.body_key
    page.draw.rectangle([60, 40, page.width - 60, 168], outline=page.rule_color, width=2)
    page.at(page.start, margin + 24, 56, "PRESCRIPTION" if not page.rtl else "روشتة طبية",
            key=body_key, size=30)
    page.at(page.start, margin + 24, 98, f"{words['rx_no']} {head['rx_no']}",
            key=body_key, size=17, fill=page.muted)
    page.at(page.start, margin + 24, 124, f"{words['date']} {head['date']}",
            key=body_key, size=17, fill=page.muted)
    page.at(page.end, margin + 24, 98, f"{words['patient']} {head['patient']}",
            key=body_key, size=17, fill=page.muted)
    page.at(page.end, margin + 24, 124, f"{words['age']} {head['age']}",
            key=body_key, size=17, fill=page.muted)
    if not page.rtl:
        page.text((60, 200), "-" * 74, key="mono", size=15, fill=page.rule_color)
    y = page.item_block(items, margin, 240, rng.uniform(1.35, 1.6))
    if not page.rtl:
        page.text((60, y + 30), "-" * 74, key="mono", size=15, fill=page.rule_color)
    page.at(page.start, margin, y + 52,
            "END OF PRESCRIPTION" if not page.rtl else "نهاية الروشتة",
            key=body_key, size=17, fill=page.muted)
    page.at(page.start, margin, 1690, "PRINTED BY ROSHTATY TEST FIXTURE - NOT A REAL PRESCRIPTION",
            key="mono", size=14, fill=page.muted)
    return page.finish()


def rng_day(rng: random.Random) -> str:
    start = date(2026, 1, 4)
    day = start + timedelta(days=rng.randrange(330))
    return day.strftime("%d %b %Y")


def rng_day_ar(rng: random.Random) -> str:
    """The same date written the way an Arabic page writes it."""
    start = date(2026, 1, 4)
    day = start + timedelta(days=rng.randrange(330))
    return f"{day.day} {ARABIC_MONTHS[day.month - 1]} {day.year}"


PAPER_LAYOUTS = {
    "hospital_letterhead": page_hospital_letterhead,
    "clinic_pad": page_clinic_pad,
    "plain_paper": page_plain_paper,
    "pharmacy_note": page_pharmacy_note,
    "digital_printout": page_digital_printout,
}


# ---------------------------------------------------------------------------
# Photographing a page
# ---------------------------------------------------------------------------


def perspective_coefficients(source, target):
    """Coefficients that map the four source corners onto the four target corners."""
    matrix = []
    for (sx, sy), (tx, ty) in zip(source, target):
        matrix.append([tx, ty, 1, 0, 0, 0, -sx * tx, -sx * ty])
        matrix.append([0, 0, 0, tx, ty, 1, -sy * tx, -sy * ty])
    a = np.array(matrix, dtype=np.float64)
    b = np.array([c for point in source for c in point], dtype=np.float64)
    return np.linalg.solve(a, b)


def desk_background(width, height, rng):
    """A wooden desk, darker toward the edges."""
    base = np.zeros((height, width, 3), dtype=np.float32)
    wood = np.array([rng.randint(96, 128), rng.randint(68, 88), rng.randint(44, 60)], dtype=np.float32)
    base[:, :] = wood
    grain = np.sin(np.linspace(0, rng.uniform(18, 34), height))[:, None, None]
    base += grain * np.array([9, 6, 4], dtype=np.float32)
    noise = np.random.RandomState(rng.randrange(2 ** 31)).normal(0, 4.0, (height, width, 3))
    base += noise
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB")


def photo_of(page_image, canvas, quad, rng, blur=0.6, shadow=True, light=True):
    """Lay a page onto a canvas at a quadrilateral and make it look photographed."""
    width, height = canvas.size
    page = page_image.resize(
        (int(page_image.width * 1.0), int(page_image.height * 1.0)), Image.LANCZOS
    )
    source = [(0, 0), (page.width, 0), (page.width, page.height), (0, page.height)]
    coeffs = perspective_coefficients(source, quad)
    warped = page.transform(
        (width, height), Image.PERSPECTIVE, coeffs, resample=Image.BICUBIC,
        fillcolor=canvas.getpixel((3, 3)),
    )
    mask = Image.new("L", (width, height), 0)
    ImageDraw.Draw(mask).polygon(quad, fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(1.2))

    out = canvas.copy()
    if shadow:
        shadow_mask = Image.new("L", (width, height), 0)
        shifted = [(x + 16, y + 20) for x, y in quad]
        ImageDraw.Draw(shadow_mask).polygon(shifted, fill=120)
        shadow_mask = shadow_mask.filter(ImageFilter.GaussianBlur(22))
        dark = Image.new("RGB", (width, height), (26, 20, 16))
        out = Image.composite(dark, out, shadow_mask.point(lambda v: int(v * 0.55)))
    out.paste(warped, (0, 0), mask)

    array = np.asarray(out, dtype=np.float32)
    if light:
        yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
        angle = rng.uniform(0, math.pi)
        gradient = (np.cos(angle) * xx / width + np.sin(angle) * yy / height)
        gradient = (gradient - gradient.min()) / (gradient.max() - gradient.min())
        low = rng.uniform(0.62, 0.82)
        array *= (low + (1.0 - low) * gradient)[:, :, None]
    if blur:
        out = Image.fromarray(np.clip(array, 0, 255).astype(np.uint8), "RGB")
        out = out.filter(ImageFilter.GaussianBlur(blur))
        array = np.asarray(out, dtype=np.float32)
    noise = np.random.RandomState(rng.randrange(2 ** 31)).normal(0, 3.2, array.shape)
    array = np.clip(array + noise, 0, 255).astype(np.uint8)
    return Image.fromarray(array, "RGB")


def add_finger(image, rng, corner):
    """A thumb holding the sheet down, over the corner the hand would grip."""
    width, height = image.size
    skin = (rng.randint(198, 222), rng.randint(152, 174), rng.randint(128, 150))
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    cx = int(min(width - 50, max(50, corner[0] - rng.randint(40, 90))))
    cy = int(min(height - 50, max(50, corner[1] + rng.randint(-60, 60))))
    radius = rng.randint(66, 92)
    box = [cx - int(radius * 0.78), cy - radius, cx + int(radius * 0.78), cy + radius]
    shadow = [box[0] - 8, box[1] - 4, box[2] + 10, box[3] + 12]
    draw.ellipse(shadow, fill=(40, 30, 26, 90))
    draw.ellipse(box, fill=skin + (238,))
    draw.ellipse([box[0] + 12, box[1] + 20, box[2] - 10, box[3] - 22],
                 fill=(min(255, skin[0] + 12), min(255, skin[1] + 10), skin[2] + 8, 214))
    overlay = overlay.filter(ImageFilter.GaussianBlur(2.6))
    image = Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB")
    return image


def finish_photo(image, rng, quality=None, grain=1.0):
    array = np.asarray(image, dtype=np.float32)
    if grain:
        noise = np.random.RandomState(rng.randrange(2 ** 31)).normal(0, 2.4 * grain, array.shape)
        array = np.clip(array + noise, 0, 255)
    out = Image.fromarray(array.astype(np.uint8), "RGB")
    if quality:
        buffer = os.path.join(tempfile.gettempdir(), f"roshtaty-corpus-{os.getpid()}.jpg")
        out.save(buffer, "JPEG", quality=quality)
        out = Image.open(buffer).convert("RGB")
        os.remove(buffer)
    return out


def page_angled_desk_photo(rng, variant, items, font_key, paper, ink):
    page = page_hospital_letterhead(rng, variant, items, font_key, paper, ink)
    canvas = desk_background(1500, 1900, rng)
    # The top edge is shorter than the bottom one: the page is tilted away from
    # the camera, which is what "photographed at an angle on a desk" means.
    left = rng.randint(70, 130)
    right = 1500 - rng.randint(60, 110)
    top = rng.randint(70, 140)
    bottom = 1900 - rng.randint(60, 120)
    inset = rng.randint(110, 185)
    quad = [
        (left + inset, top),
        (right - inset + rng.randint(-30, 40), top + rng.randint(-50, 70)),
        (right, bottom),
        (left, bottom - rng.randint(0, 50)),
    ]
    photo = photo_of(page, canvas, quad, rng, blur=rng.uniform(0.4, 1.0))
    return finish_photo(photo, rng, quality=rng.choice([None, 72, 80]))


def page_handheld_photo(rng, variant, items, font_key, paper, ink):
    page = page_clinic_pad(rng, variant, items, font_key, paper, ink)
    canvas = desk_background(1300, 1800, rng)
    # Held in the hand: a steeper keystone than the desk photo, and the sheet
    # runs off the bottom of the frame.
    left = rng.randint(30, 90)
    right = 1300 - rng.randint(20, 80)
    top = rng.randint(60, 150)
    inset = rng.randint(120, 190)
    quad = [
        (left + inset, top),
        (right - inset + rng.randint(-40, 40), top + rng.randint(40, 120)),
        (right + rng.randint(20, 70), 1800),
        (left - rng.randint(10, 60), 1800),
    ]
    photo = photo_of(page, canvas, quad, rng, blur=rng.uniform(1.0, 1.8))
    grip = ((quad[1][0] + quad[2][0]) / 2, (quad[1][1] + quad[2][1]) / 2)
    photo = add_finger(photo, rng, grip)
    return finish_photo(photo, rng, quality=rng.choice([70, 78]), grain=1.4)


PHOTO_LAYOUTS = {
    "angled_desk_photo": page_angled_desk_photo,
    "handheld_photo": page_handheld_photo,
}


# ---------------------------------------------------------------------------
# Building the corpus
# ---------------------------------------------------------------------------


def render_page(fmt: str, variant_name: str, items: list[dict], rng: random.Random) -> Image.Image:
    variant = VARIANTS[variant_name]
    font_key = variant["font"]
    ink = pick(rng, HAND_INKS if variant["ink"] == "hand" else PRINT_INKS)
    paper = pick(rng, PAPERS)
    if fmt in PHOTO_LAYOUTS:
        return PHOTO_LAYOUTS[fmt](rng, variant, items, font_key, paper, ink)
    return PAPER_LAYOUTS[fmt](rng, variant, items, font_key, paper, ink)


def build(out_dir: str, db_path: str, seed: int, formats, variants, quiet=False) -> dict:
    if not features.check("raqm"):
        raise SystemExit(
            "Pillow was built without libraqm, so Arabic text would be drawn unjoined "
            "and the corpus would not be the pages it claims to be. Install a Pillow "
            "with raqm support before building the corpus."
        )

    pool = load_pool(db_path)
    weighted = weight_forms(pool)
    pair_bank = build_pair_bank(pool, db_path)
    if not pool:
        raise SystemExit(f"No usable products in {db_path}")

    images_dir = os.path.join(out_dir, "images")
    os.makedirs(images_dir, exist_ok=True)

    entries: list[dict] = []
    for fmt in formats:
        if fmt == "repo_sample":
            continue  # copied in below, with hand-written ground truth
        os.makedirs(os.path.join(images_dir, fmt), exist_ok=True)
        for variant_name in variants:
            image_id = f"{fmt}--{variant_name}"
            rng = random.Random(f"{seed}:{image_id}")
            variant = VARIANTS[variant_name]
            mess = {
                "repeat": bool(variant.get("messy")),
                "unclear_strength": bool(variant.get("messy")),
                "dense": bool(variant.get("messy")),
                "scribble": bool(variant.get("scribble")),
            }
            items = make_items(rng, pool, weighted, pair_bank, variant["script"], mess)
            image = render_page(fmt, variant_name, items, rng)
            path = os.path.join(images_dir, fmt, f"{image_id}.png")
            image.save(path, "PNG", optimize=True)
            with open(path, "rb") as handle:
                digest = hashlib.sha256(handle.read()).hexdigest()
            entries.append(
                {
                    "id": image_id,
                    "path": os.path.relpath(path, out_dir),
                    "format": fmt,
                    "format_description": FORMAT_DESCRIPTION[fmt],
                    "variant": variant_name,
                    "font_key": variant["font"],
                    "font_family": FONTS[variant["font"]]["family"],
                    "font_style": FONTS[variant["font"]]["style"],
                    "script": variant["script"],
                    "size": image.size,
                    "sha256": digest,
                    "items": items,
                }
            )
            if not quiet:
                print(f"  {image_id:<42} {len(items)} items  {image.size[0]}x{image.size[1]}")

    for sample in (REPO_SAMPLES if "repo_sample" in formats else []):
        source = os.path.join(REPO_ROOT, sample["source"])
        if not os.path.exists(source):
            raise SystemExit(f"sample image missing: {sample['source']}")
        os.makedirs(os.path.join(images_dir, "repo_sample"), exist_ok=True)
        target = os.path.join(images_dir, "repo_sample", os.path.basename(sample["source"]))
        shutil.copyfile(source, target)
        with open(target, "rb") as handle:
            digest = hashlib.sha256(handle.read()).hexdigest()
        items = []
        for position, (text, brand, strength, form, product_id, note) in enumerate(sample["lines"]):
            items.append(
                {
                    "item_id": f"i{position}",
                    "rendered_text": text,
                    "language": "latin",
                    "tier": "community" if product_id else "absent",
                    "product_id": product_id,
                    "brand_name": brand,
                    "brand_key": " ".join(normalize.name_tokens(brand)),
                    "form_code": form,
                    "form_family": form,
                    "strength": strength,
                    "strength_unclear": False,
                    "repeat_of": None,
                    "scribbled": False,
                    "note": note,
                }
            )
        entries.append(
            {
                "id": sample["id"],
                "path": os.path.relpath(target, out_dir),
                "format": "repo_sample",
                "format_description": FORMAT_DESCRIPTION["repo_sample"],
                "variant": "repo_sample",
                "font_key": "sans",
                "font_family": "Segoe UI (drawn on Windows)",
                "font_style": "sans",
                "script": "latin",
                "size": list(Image.open(target).size),
                "sha256": digest,
                "source": "repo",
                "items": items,
            }
        )
        if not quiet:
            print(f"  {sample['id']:<42} {len(items)} items  copied")

    manifest = {
        "version": 1,
        "generated_by": "evals/build_corpus.py",
        "seed": seed,
        "database": os.path.relpath(db_path, REPO_ROOT),
        "database_sha256": file_sha256(db_path),
        "python": sys.version.split()[0],
        "pillow": getattr(__import__("PIL"), "__version__", "unknown"),
        "repo_samples": [sample["id"] for sample in REPO_SAMPLES] if "repo_sample" in formats else [],
        "fonts": {
            key: {k: v for k, v in value.items() if k != "size"}
            for key, value in FONTS.items()
        },
        "formats": list(formats),
        "variants": list(variants),
        "image_count": len(entries),
        "item_count": sum(len(entry["items"]) for entry in entries),
        "images": entries,
    }
    manifest_path = os.path.join(out_dir, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=1, sort_keys=True)
        handle.write("\n")
    return manifest


def file_sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default=CORPUS_DIR, help="corpus directory (default evals/corpus)")
    parser.add_argument("--db", default=DEFAULT_DB, help="medicine database")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--formats", nargs="+", choices=list(FORMATS), default=list(FORMATS))
    parser.add_argument("--variants", nargs="+", choices=list(VARIANTS), default=list(VARIANTS))
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)

    manifest = build(args.out, args.db, args.seed, args.formats, args.variants, args.quiet)
    if not args.quiet:
        print(
            f"\n{manifest['image_count']} images, {manifest['item_count']} medicine lines, "
            f"seed {manifest['seed']}\nmanifest: {os.path.join(args.out, 'manifest.json')}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
