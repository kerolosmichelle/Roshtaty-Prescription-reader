"""Standalone medicine lookup over data/roshtaty_medicines.db.

This module is deliberately self-contained: it opens the medicine database
read-only and answers one question - "which medicines are named in this block
of OCR text?". It does not import, call or change the OCR, parser, predictor
or Flask app code, and it never writes to the database.

Public API
----------
    from backend.medicines_lookup import lookup

    matches = lookup("Rx: Augmentin 1 gm tab 1x2, Panadol 500 mg 1x3")
    for m in matches:
        print(m["brand_name"], m["generic_name"], m["confidence"])

Each match says which tier it came from ("community" or "official_eda"), so a
name found only in the official registry is never confused with a product that
also carries composition. A match is returned only when its confidence is at
or above the limit (default 0.85). Text that names nothing in the database
returns [].

CLI
---
    python backend/medicines_lookup.py "Augmentin 1 gm" [--min 0.85] [--limit 5] [--db PATH]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
import threading
from difflib import SequenceMatcher

DEFAULT_MIN_CONFIDENCE = 0.85
DEFAULT_LIMIT = 5
MAX_SPAN_WORDS = 3

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB_PATH = os.path.join(_REPO_ROOT, "data", "roshtaty_medicines.db")

# Arabic letters are folded so OCR output and the database spellings meet.
_AR_FOLD = str.maketrans(
    {
        "\u0623": "\u0627",  # أ -> ا
        "\u0625": "\u0627",  # إ -> ا
        "\u0622": "\u0627",  # آ -> ا
        "\u0649": "\u064a",  # ى -> ي
        "\u0629": "\u0647",  # ة -> ه
        "\u0624": "\u0648",  # ؤ -> و
        "\u0626": "\u064a",  # ئ -> ي
    }
)
_AR_MARKS = re.compile(r"[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u0640]")
_NON_WORD = re.compile(r"[^0-9A-Z\u0600-\u06ff]+")

# Split a combination name into its parts: "Amoxicillin+Clavulanic Acid",
# "Paracetamol(Acetaminophen)", "Sulfamethoxazole and Trimethoprim".
_NAME_SPLIT = re.compile(r"[()\[\]{}/+,;]|\bAND\b")
MIN_VARIANT_LEN = 5

_DOSE_TOKEN = re.compile(
    r"(?<![0-9A-Z])\d+(?:\.\d+)?\s*(?:MG|MCG|G|GM|IU|ML|%|TAB|TABS|CAP|CAPS)?(?![A-Z])"
)
_DOSE_ONLY = re.compile(r"^[0-9]+(?:\.[0-9]+)?(?:MG|MCG|GM|G|IU|ML|%)?$|^[X*]$|^[0-9]*X[0-9]+$")
_PREFIX_LEN = 3

# Dosage-form words that show up on a prescription line.
_FORM_WORDS = {
    "TAB": "tablet",
    "TABS": "tablet",
    "TABLET": "tablet",
    "TABLETS": "tablet",
    "CAP": "capsule",
    "CAPS": "capsule",
    "CAPSULE": "capsule",
    "CAPSULES": "capsule",
    "SYR": "syrup",
    "SYRUP": "syrup",
    "SUSP": "suspension",
    "SUSPENSION": "suspension",
    "SACHET": "sachet",
    "SACHETS": "sachet",
    "SUPP": "suppository",
    "SUPPOSITORY": "suppository",
    "CREAM": "cream",
    "OINT": "ointment",
    "OINTMENT": "ointment",
    "GEL": "gel",
    "LOTION": "lotion",
    "VIAL": "vial",
    "AMP": "ampoule",
    "AMPOULE": "ampoule",
    "INHALER": "inhaler",
    "SPRAY": "spray",
    "MOUTHWASH": "mouthwash",
}


def normalize(text: str) -> str:
    """Fold case, Arabic letter variants and punctuation; collapse spaces."""
    if not text:
        return ""
    out = text.strip().upper().translate(_AR_FOLD)
    out = _AR_MARKS.sub("", out)
    out = _NON_WORD.sub(" ", out)
    return re.sub(r"\s+", " ", out).strip()


def _compact_doses(text: str) -> str:
    """Join a number to the unit after it, so '1 gm' and '1GM' compare equal."""
    return re.sub(r"(?<=[0-9])\s+(?=[A-Z%])", "", text)


def _name_variants(name: str) -> set[str]:
    """The name itself plus each part of a combination name."""
    variants = set()
    whole = normalize(name)
    if whole:
        variants.add(whole)
    for piece in _NAME_SPLIT.split(name or ""):
        part = normalize(piece)
        if len(part) >= MIN_VARIANT_LEN and not _DOSE_TOKEN.fullmatch(part):
            variants.add(part)
    return variants


def _is_dose_span(span: str) -> bool:
    """True for spans that are only numbers or dose counts ('500', '500 MG', '1X3')."""
    tokens = span.split()
    if not tokens:
        return True
    return all(_DOSE_ONLY.match(token) or token in {"MG", "MCG", "GM", "G", "IU", "ML", "%", "TAB", "TABS", "CAP", "CAPS"} for token in tokens)


def _candidate_spans(text: str, max_words: int = MAX_SPAN_WORDS) -> set[str]:
    """Every 1..max_words word run in the text, normalized, doses dropped."""
    spans: set[str] = set()
    for line in re.split(r"[\r\n]+", text or ""):
        words = normalize(line).split()
        for size in range(1, max_words + 1):
            for start in range(len(words) - size + 1):
                span = " ".join(words[start : start + size])
                if not _is_dose_span(span):
                    spans.add(span)
    return spans


def _score(span: str, name: str) -> tuple[float, str]:
    """Similarity of one candidate span to one database name, with its kind."""
    if not span or not name:
        return 0.0, "none"
    if span == name:
        return 1.0, "exact"
    if len(span) > len(name) and f" {name} " in f" {span} ":
        return 0.95, "exact_phrase"
    if len(name) > len(span) and f" {span} " in f" {name} " and len(span) >= MIN_VARIANT_LEN:
        return 0.90, "brand_family"
    if min(len(span), len(name)) < 4:
        return 0.0, "none"
    return SequenceMatcher(None, span, name).ratio(), "fuzzy"


class MedicineLookup:
    """Read-only matcher over one copy of the medicines database."""

    def __init__(self, db_path: str | None = None):
        self.db_path = os.path.abspath(db_path or DEFAULT_DB_PATH)
        if not os.path.isfile(self.db_path):
            raise FileNotFoundError(
                f"Medicine database not found at {self.db_path}. "
                "Expected data/roshtaty_medicines.db next to backend/."
            )
        self._lock = threading.Lock()
        self._names: list[dict] | None = None
        self._exact: dict[str, list[int]] | None = None
        self._by_token: dict[str, set[int]] | None = None
        self._by_prefix: dict[str, set[int]] | None = None
        self._products: dict[tuple[str, int], dict] | None = None
        self._connection: sqlite3.Connection | None = None

    # -- database access ---------------------------------------------------

    def _connect(self) -> sqlite3.Connection:
        if self._connection is None:
            uri = "file:" + self.db_path.replace("?", "%3f") + "?mode=ro"
            conn = sqlite3.connect(uri, uri=True, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA query_only = ON")
            self._connection = conn
        return self._connection

    def _load(self) -> None:
        """Read names and product rows once and keep them in memory."""
        with self._lock:
            if self._names is not None:
                return
            conn = self._connect()

            has_view = bool(
                conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type = 'view' AND name = 'v_rx_products'"
                ).fetchone()
            )
            if has_view:
                # The merged database exposes both tiers through one view:
                # community products (with composition) and official registry
                # products (names and dosage forms only).
                rows = conn.execute(
                    """
                    SELECT tier, product_id, name, name_ar, form_code, form_name,
                           strength_text, manufacturer, source_name, has_composition
                    FROM v_rx_products
                    """
                )
            else:
                rows = conn.execute(
                    """
                    SELECT 'community' AS tier, m.id AS product_id, m.brand_name AS name,
                           m.brand_name_ar AS name_ar, f.code AS form_code, f.name_en AS form_name,
                           m.strength_text, m.manufacturer, s.name AS source_name,
                           EXISTS(SELECT 1 FROM rx_medicine_ingredients mi
                                  WHERE mi.medicine_id = m.id) AS has_composition
                    FROM rx_medicines m
                    LEFT JOIN rx_dosage_forms f ON f.id = m.form_id
                    LEFT JOIN rx_sources s ON s.id = m.source_id
                    """
                )

            products: dict[tuple[str, int], dict] = {}
            for row in rows:
                item = dict(row)
                products[(item["tier"], item["product_id"])] = item

            # Composition belongs to community products. Official products pick
            # it up only through the link table, and that is flagged, not implied.
            community_generics: dict[int, list[str]] = {}
            for row in conn.execute(
                """
                SELECT mi.medicine_id, i.name AS ingredient_name
                FROM rx_medicine_ingredients mi
                JOIN rx_ingredients i ON i.id = mi.ingredient_id
                ORDER BY i.name
                """
            ):
                community_generics.setdefault(row["medicine_id"], []).append(row["ingredient_name"])

            linked_generics: dict[int, list[str]] = {}
            if has_view:
                for row in conn.execute(
                    """
                    SELECT DISTINCT m.eda_product_id, i.name AS ingredient_name
                    FROM rx_product_matches m
                    JOIN rx_medicine_ingredients mi ON mi.medicine_id = m.community_medicine_id
                    JOIN rx_ingredients i ON i.id = mi.ingredient_id
                    ORDER BY i.name
                    """
                ):
                    linked_generics.setdefault(row["eda_product_id"], []).append(row["ingredient_name"])

            for (tier, product_id), product in products.items():
                if tier == "community":
                    product["generic_names"] = community_generics.get(product_id, [])
                    product["generic_from"] = "community product"
                else:
                    product["generic_names"] = linked_generics.get(product_id, [])
                    product["generic_from"] = "linked community product"
                product["strength_normalized"] = _compact_doses(normalize(product["strength_text"] or ""))

            names: list[dict] = []
            exact: dict[str, list[int]] = {}
            by_token: dict[str, set[int]] = {}
            by_prefix: dict[str, set[int]] = {}

            def add(name_text: str, kind: str, tier: str, product_id: int) -> None:
                for variant in _name_variants(name_text):
                    slot = len(names)
                    names.append({"name": variant, "kind": kind, "tier": tier, "product_id": product_id})
                    exact.setdefault(variant, []).append(slot)
                    for token in variant.split():
                        if len(token) >= 3:
                            by_token.setdefault(token, set()).add(slot)
                    by_prefix.setdefault(variant[:_PREFIX_LEN], set()).add(slot)

            for (tier, product_id), product in products.items():
                if product["name"]:
                    add(product["name"], "brand", tier, product_id)
                if product["name_ar"]:
                    add(product["name_ar"], "brand", tier, product_id)
                for ingredient_name in product["generic_names"]:
                    add(ingredient_name, "generic", tier, product_id)

            self._products = products
            self._names = names
            self._exact = exact
            self._by_token = by_token
            self._by_prefix = by_prefix

    # -- matching ----------------------------------------------------------

    def _candidate_slots(self, span: str) -> set[int]:
        slots: set[int] = set()
        for token in span.split():
            if len(token) >= 3:
                slots.update(self._by_token.get(token, ()))
        if len(span) >= MIN_VARIANT_LEN:
            slots.update(self._by_prefix.get(span[:_PREFIX_LEN], ()))
        return slots

    def lookup(
        self,
        ocr_text: str,
        min_confidence: float | None = None,
        limit: int = DEFAULT_LIMIT,
    ) -> list[dict]:
        """Return the medicines named in ocr_text, best match first.

        Matches below the confidence limit are dropped, so unrecognisable or
        unknown text returns an empty list rather than a guess.
        """
        threshold = DEFAULT_MIN_CONFIDENCE if min_confidence is None else float(min_confidence)
        spans = _candidate_spans(ocr_text)
        if not spans:
            return []
        self._load()

        haystack = " " + _compact_doses(normalize(ocr_text)) + " "
        form_words = {
            _FORM_WORDS[token] for token in normalize(ocr_text).split() if token in _FORM_WORDS
        }

        best: dict[tuple[str, int, str], tuple[float, str, str]] = {}
        for span in spans:
            slots = set(self._exact.get(span, ()))
            slots |= self._candidate_slots(span)
            for slot in slots:
                entry = self._names[slot]
                score, match_type = _score(span, entry["name"])
                if score < threshold:
                    continue
                key = (entry["tier"], entry["product_id"], entry["kind"])
                if score > best.get(key, (0.0,))[0]:
                    best[key] = (score, match_type, span)

        results: dict[tuple[str, int], dict] = {}
        for (tier, product_id, kind), (score, match_type, span) in best.items():
            product = self._products[(tier, product_id)]
            strength_hit = bool(product["strength_normalized"]) and (
                f" {product['strength_normalized']} " in haystack
            )
            form_hit = bool(product["form_code"]) and product["form_code"] in form_words
            confidence = min(1.0, score + (0.03 if strength_hit else 0.0) + (0.03 if form_hit else 0.0))
            if confidence < threshold:
                continue
            key = (tier, product_id)
            current = results.get(key)
            if current is not None and current["confidence"] >= confidence:
                continue
            results[key] = {
                "tier": tier,
                "product_id": product_id,
                "brand_name": product["name"],
                "brand_name_ar": product["name_ar"],
                "generic_name": ", ".join(product["generic_names"]) or None,
                "generic_name_from": product["generic_from"] if product["generic_names"] else None,
                "dosage_form": product["form_name"],
                "strength": product["strength_text"],
                "manufacturer": product["manufacturer"],
                "source": product["source_name"],
                "confidence": round(confidence, 3),
                "matched_on": kind,
                "match_type": match_type,
                "matched_text": span,
                "strength_confirmed": strength_hit,
                "form_confirmed": form_hit,
            }

        ordered = sorted(
            results.values(),
            key=lambda m: (
                -m["confidence"],
                m["tier"] != "community",
                m["matched_on"] != "brand",
                not m["strength_confirmed"],
                not m["form_confirmed"],
                m["brand_name"] or "",
                m["strength"] or "",
            ),
        )

        # One line per product: registry rows repeat the same brand, form and
        # strength once per pack size, which is noise for OCR matching.
        seen: dict[tuple, dict] = {}
        collapsed: list[dict] = []
        for item in ordered:
            key = (item["tier"], item["brand_name"], item["dosage_form"], item["strength"])
            if key in seen:
                seen[key]["other_pack_sizes"] += 1
                continue
            item["other_pack_sizes"] = 0
            seen[key] = item
            collapsed.append(item)
        return collapsed[:limit]


_CACHE: dict[str, MedicineLookup] = {}
_CACHE_LOCK = threading.Lock()


def get_lookup(db_path: str | None = None) -> MedicineLookup:
    """Shared reader for one database file (built once per process)."""
    path = os.path.abspath(db_path or DEFAULT_DB_PATH)
    with _CACHE_LOCK:
        instance = _CACHE.get(path)
        if instance is None:
            instance = MedicineLookup(path)
            _CACHE[path] = instance
        return instance


def lookup(
    ocr_text: str,
    db_path: str | None = None,
    min_confidence: float | None = None,
    limit: int = DEFAULT_LIMIT,
) -> list[dict]:
    """Convenience wrapper: lookup(ocr_text) -> list of medicine dicts."""
    return get_lookup(db_path).lookup(ocr_text, min_confidence=min_confidence, limit=limit)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Look up medicines named in a block of OCR text.")
    parser.add_argument("text", nargs="+", help="OCR text to search (quote it)")
    parser.add_argument("--db", default=None, help="Path to roshtaty_medicines.db")
    parser.add_argument("--min", type=float, default=DEFAULT_MIN_CONFIDENCE, help="Confidence limit (0-1)")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="Maximum matches to print")
    args = parser.parse_args(argv)
    text = " ".join(args.text)
    matches = lookup(text, db_path=args.db, min_confidence=args.min, limit=args.limit)
    if not matches:
        print(f"No match at or above {args.min:.2f}.")
        return 1
    print(json.dumps(matches, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
