"""Resolve a garbled OCR line to the closest medicine in the database.

The OCR engine rarely returns a clean brand name. It splits words ("xi thro"),
swaps digits for letters ("Z1THRO"), drops letters and glues strengths on
("500MG24"). This module turns any such line into the best candidate product
from data/roshtaty_medicines.db, with a score and a confidence band, and keeps
the raw line next to it so a wrong pick can be spotted later.

It never returns an empty answer for a line that carries a name: a line with
letters always gets its closest product, even at low confidence, and the low
band plus `needs_review` says the pick is weak.
"""

from __future__ import annotations

import os
import re
import sqlite3
import threading
from difflib import SequenceMatcher

from . import normalize

_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_REPO_ROOT = os.path.dirname(_BACKEND_DIR)
DEFAULT_DB_PATH = os.path.join(_REPO_ROOT, "data", "roshtaty_medicines.db")

HIGH_BAND = 0.85
MEDIUM_BAND = 0.70
MAX_SPAN_TOKENS = 3
_FALLBACK_CANDIDATES = 400

# A ratio match, or a pick that contradicts a dosage form or strength written on
# the line, is never allowed to claim the high band. It can still be the best
# answer available, but it is said with less certainty and it asks for review.
UNCERTAIN_CEILING = 0.84

# Two products this close to each other are a coin toss, so the pick is flagged
# for review even when it lands in the high band.
AMBIGUITY_GAP = 0.03

# What the rest of the line is worth when it agrees with a product. A dosage
# form word and a strength spelled out in the product's own name are strong
# evidence that this row, and not a sibling row, is the one on the paper.
FORM_BONUS = 0.08
NAME_STRENGTH_BONUS = 0.04
COVERAGE_BONUS = 0.04

# Dosage forms that a prescription line usually means, most common first.
_FORM_ORDER = {
    "tablet": 0, "capsule": 1, "sachet": 2, "syrup": 3, "suspension": 4,
    "drops": 5, "cream": 6, "ointment": 7, "gel": 8, "spray": 9, "inhaler": 10,
    "suppository": 11, "injection": 12, "vial": 12, "ampoule": 12, "solution": 13,
}

_BARE_NUMBER = re.compile(r"(?<![0-9.])(\d{2,4})(?![0-9.])")
_ARABIC_LETTER = re.compile(r"[\u0621-\u064a]")


def _trigrams(text: str) -> set[str]:
    """Character trigrams of a compact name, with boundary markers."""
    padded = f"^{text}$"
    if len(padded) < 3:
        return {padded}
    return {padded[i : i + 3] for i in range(len(padded) - 2)}


def _band(confidence: float) -> str:
    if confidence >= HIGH_BAND:
        return "high"
    if confidence >= MEDIUM_BAND:
        return "medium"
    return "low"


def _arabic_aliases(name_ar: str | None) -> list[str]:
    """The Arabic names a prescription line could carry for this product.

    The Arabic name in the database often has the pack and the dosage form
    transliterated onto it ("أدول 24 كابليتس"), which no one writes on a
    prescription. The whole name is kept, and so is the brand part in front of
    that: one word, then two. A name with no Arabic letters is skipped, since it
    cannot match an Arabic line.
    """
    if not name_ar:
        return []
    folded = normalize.fold(name_ar)
    if not _ARABIC_LETTER.search(folded):
        return []
    words = folded.split()
    aliases = [" ".join(words)]
    for size in (1, 2):
        if len(words) > size:
            prefix = " ".join(words[:size])
            if len(normalize.compact(prefix)) >= 3:
                aliases.append(prefix)
    seen: set[str] = set()
    return [alias for alias in aliases if not (alias in seen or seen.add(alias))]


class MedicineIndex:
    """Read-only index of every product name in the medicines database."""

    def __init__(self, db_path: str | None = None):
        self.db_path = os.path.abspath(db_path or DEFAULT_DB_PATH)
        if not os.path.isfile(self.db_path):
            raise FileNotFoundError(
                f"Medicine database not found at {self.db_path}. "
                "Expected data/roshtaty_medicines.db next to backend/."
            )
        self._lock = threading.Lock()
        self._connection: sqlite3.Connection | None = None
        self._loaded = False
        self._products: dict[tuple[str, int], dict] = {}
        self._aliases: list[dict] = []
        self._trigram_index: dict[str, list[int]] = {}
        self._brand_compacts: list[tuple[str, str]] = []
        self._ingredients: dict[tuple[str, int], list[dict]] = {}

    # -- database ----------------------------------------------------------

    def _connect(self) -> sqlite3.Connection:
        if self._connection is None:
            uri = "file:" + self.db_path.replace("?", "%3f") + "?mode=ro"
            conn = sqlite3.connect(uri, uri=True, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA query_only = ON")
            self._connection = conn
        return self._connection

    def _load(self) -> None:
        with self._lock:
            if self._loaded:
                return
            conn = self._connect()

            for row in conn.execute(
                """
                SELECT tier, product_id, name, name_ar, form_code, form_name,
                       strength_text, manufacturer, has_composition
                FROM v_rx_products
                """
            ):
                product = dict(row)
                # Official rows often carry the strength inside the name and
                # leave the strength column empty, so both count.
                product["name_strength_parts"] = {
                    part.replace(",", ".") for part in normalize.strengths(product["name"] or "")
                }
                product["strength_parts"] = normalize.strength_components(
                    product["name_strength_parts"]
                    | {
                        part.replace(",", ".")
                        for part in normalize.strengths(product["strength_text"] or "")
                    }
                )
                product["form_family"] = normalize.form_family(product["form_code"])
                product["generic_names"] = []
                self._products[(product["tier"], product["product_id"])] = product

            # Composition: community products carry it directly; official
            # products inherit it only through the link table.
            for row in conn.execute(
                """
                SELECT mi.medicine_id, i.id AS ingredient_id, i.name, i.drug_class
                FROM rx_medicine_ingredients mi
                JOIN rx_ingredients i ON i.id = mi.ingredient_id
                """
            ):
                self._ingredients.setdefault(("community", row["medicine_id"]), []).append(
                    {"id": row["ingredient_id"], "name": row["name"], "drug_class": row["drug_class"]}
                )

            linked: dict[int, list[dict]] = {}
            for row in conn.execute(
                """
                SELECT DISTINCT m.eda_product_id, i.id AS ingredient_id, i.name, i.drug_class
                FROM rx_product_matches m
                JOIN rx_medicine_ingredients mi ON mi.medicine_id = m.community_medicine_id
                JOIN rx_ingredients i ON i.id = mi.ingredient_id
                """
            ):
                linked.setdefault(row["eda_product_id"], []).append(
                    {"id": row["ingredient_id"], "name": row["name"], "drug_class": row["drug_class"]}
                )
            for key, items in list(self._ingredients.items()):
                if key[0] == "community":
                    product = self._products.get(key)
                    if product is not None:
                        product["generic_names"] = sorted({item["name"] for item in items})
            for product_key, product in self._products.items():
                if product_key[0] == "official_eda":
                    items = linked.get(product_key[1], [])
                    self._ingredients[product_key] = items
                    product["generic_names"] = sorted({item["name"] for item in items})

            aliases: list[dict] = []
            trigram_index: dict[str, list[int]] = {}
            brands: dict[str, str] = {}

            def add_alias(text: str, kind: str, tier: str, product_id: int) -> None:
                folded = normalize.fold(text)
                if not folded:
                    return
                slot = len(aliases)
                aliases.append(
                    {
                        "text": folded,
                        "compact": normalize.compact(folded),
                        "kind": kind,
                        "tier": tier,
                        "product_id": product_id,
                    }
                )
                for gram in _trigrams(aliases[slot]["compact"]):
                    trigram_index.setdefault(gram, []).append(slot)

            for key, product in self._products.items():
                tier, product_id = key
                if product["name"]:
                    add_alias(product["name"], "brand", tier, product_id)
                    brands.setdefault(normalize.compact(product["name"]), product["name"])
                for arabic in _arabic_aliases(product["name_ar"]):
                    add_alias(arabic, "brand_ar", tier, product_id)
                for generic in product["generic_names"]:
                    add_alias(generic, "generic", tier, product_id)

            self._aliases = aliases
            self._trigram_index = trigram_index
            self._brand_compacts = [(compact, display) for compact, display in brands.items()]
            self._loaded = True

    # -- accessors ---------------------------------------------------------

    def product(self, tier: str, product_id: int) -> dict | None:
        self._load()
        return self._products.get((tier, product_id))

    def ingredients(self, tier: str, product_id: int) -> list[dict]:
        """Active ingredients of a product, empty when the database has none."""
        self._load()
        return list(self._ingredients.get((tier, product_id), []))

    def all_products(self) -> list[dict]:
        """Every product row, for the substitution scan."""
        self._load()
        return list(self._products.values())

    def product_count(self) -> int:
        self._load()
        return len(self._products)

    # -- matching ----------------------------------------------------------

    def _candidate_slots(self, span_compact: str) -> list[int]:
        grams = _trigrams(span_compact)
        if not grams:
            return []
        needed = 2 if len(grams) >= 3 else 1
        counts: dict[int, int] = {}
        for gram in grams:
            for slot in self._trigram_index.get(gram, ()):
                counts[slot] = counts.get(slot, 0) + 1
        return [slot for slot, hit in counts.items() if hit >= needed]

    def _fallback_slots(self, span_compact: str) -> list[tuple[int, float]]:
        """Cheap scan of brand names when no trigram matched at all."""
        scored: list[tuple[float, str]] = []
        matcher = SequenceMatcher()
        matcher.set_seq2(span_compact)
        for compact_name, _display in self._brand_compacts:
            matcher.set_seq1(compact_name)
            if matcher.real_quick_ratio() < 0.55 or matcher.quick_ratio() < 0.55:
                continue
            scored.append((matcher.ratio(), compact_name))
        scored.sort(reverse=True)
        wanted = {name for _score, name in scored[:_FALLBACK_CANDIDATES]}
        slots: list[tuple[int, float]] = []
        for slot, alias in enumerate(self._aliases):
            if alias["kind"] in ("brand", "brand_ar") and alias["compact"] in wanted:
                slots.append((slot, dict(scored).get(alias["compact"], 0.0)))
        return slots

    @staticmethod
    def _span_score(span: str, name: str) -> tuple[float, str]:
        """Similarity of one candidate span to one alias, with how it matched."""
        if not span or not name:
            return 0.0, "none"
        if span == name:
            return 1.0, "exact"
        if len(span) >= 4 and name.startswith(span):
            return min(0.99, 0.90 + 0.10 * len(span) / len(name)), "prefix"
        if len(name) >= 5 and span.startswith(name):
            return 0.88, "name_prefix"
        if len(span) >= 5 and span in name:
            return 0.84, "contained"
        if len(span) >= 4 and name in span:
            return 0.80, "contains_name"
        if min(len(span), len(name)) < 3:
            return 0.0, "none"
        return SequenceMatcher(None, span, name).ratio(), "fuzzy"

    def _spans(self, line: str) -> list[tuple[str, str]]:
        """Name spans of a line: single tokens, pairs, triples and word merges."""
        name_tokens = normalize.name_tokens(line)
        spans: list[tuple[str, str]] = []
        seen: set[str] = set()
        for start in range(len(name_tokens)):
            for size in range(1, MAX_SPAN_TOKENS + 1):
                window = name_tokens[start : start + size]
                if not window:
                    continue
                for text in (" ".join(window), "".join(window)):
                    folded = normalize.fold(text)
                    key = normalize.compact(folded)
                    if len(key) < 3 or key in seen:
                        continue
                    seen.add(key)
                    spans.append((folded, key))
        return spans

    def match_line(self, raw_line: str, limit: int = 5) -> dict:
        """Best product for one OCR line, with score, band and review flag."""
        raw = raw_line or ""
        self._load()
        spans = self._spans(raw)
        if not spans:
            return {
                "raw_line": raw,
                "candidate": None,
                "alternatives": [],
                "needs_review": True,
                "review_reason": "the line has no name-like text",
                "score": 0.0,
                "band": "low",
            }

        best_by_alias: dict[int, tuple[float, str, str, int]] = {}
        for folded, compact_span in spans:
            slots = self._candidate_slots(compact_span)
            if not slots:
                slots = [slot for slot, _score in self._fallback_slots(compact_span)]
            for slot in slots:
                alias = self._aliases[slot]
                score, kind = self._span_score(compact_span, alias["compact"])
                if score <= 0:
                    continue
                current = best_by_alias.get(slot)
                if current is None or score > current[0]:
                    best_by_alias[slot] = (score, kind, folded, len(compact_span))

        if not best_by_alias:
            # Last resort: compare the line against every brand name and keep
            # the closest one, however weak, so a medicine line is never empty.
            compact_line = normalize.compact(raw)
            best_score, best_name = 0.0, ""
            matcher = SequenceMatcher()
            matcher.set_seq2(compact_line)
            for compact_name, _display in self._brand_compacts:
                matcher.set_seq1(compact_name)
                ratio = matcher.ratio()
                if ratio > best_score:
                    best_score, best_name = ratio, compact_name
            if best_name:
                for slot, alias in enumerate(self._aliases):
                    if alias["compact"] == best_name:
                        best_by_alias[slot] = (best_score, "fuzzy", compact_line, len(compact_line))
        if not best_by_alias:
            return {
                "raw_line": raw,
                "candidate": None,
                "alternatives": [],
                "needs_review": True,
                "review_reason": "no medicine name in the database is close to this line",
                "score": 0.0,
                "band": "low",
            }

        line_strengths = normalize.strengths(raw)
        line_strength_parts = normalize.strength_components(line_strengths)
        line_forms = normalize.forms(raw)
        line_length = max(1, len(normalize.compact(raw)))
        products: dict[tuple[str, int], dict] = {}

        for slot, (score, kind, folded_span, span_length) in best_by_alias.items():
            alias = self._aliases[slot]
            product = self._products[(alias["tier"], alias["product_id"])]
            strength_confirmed = bool(line_strength_parts & product["strength_parts"])
            name_strength_confirmed = bool(
                line_strength_parts & normalize.strength_components(product["name_strength_parts"])
            )
            if not strength_confirmed and not line_strengths:
                # "Zithromax 500" names a strength without its unit.
                bare = set(_BARE_NUMBER.findall(normalize.fold(raw)))
                strength_confirmed = bool(bare & {part[: len(part) - len(part.lstrip("0123456789"))]
                                                  for part in product["strength_parts"]})
            form_confirmed = bool(line_forms) and product["form_family"] in line_forms
            # How much of the line this alias explains. The longer name wins a tie
            # against a shorter one it starts with ("Glucophage Xr" over "Glucophage").
            coverage = min(1.0, span_length / line_length)
            adjusted = (
                score
                + (FORM_BONUS if form_confirmed else 0.0)
                + (NAME_STRENGTH_BONUS if name_strength_confirmed else 0.0)
                + COVERAGE_BONUS * coverage
            )
            confidence = adjusted + (0.03 if strength_confirmed else 0.0)
            if kind == "fuzzy":
                confidence = min(confidence, UNCERTAIN_CEILING)
            if line_forms and not form_confirmed:
                confidence = min(confidence, UNCERTAIN_CEILING)
            if line_strengths and not strength_confirmed:
                confidence = min(confidence, UNCERTAIN_CEILING)
            confidence = round(min(1.0, confidence), 3)

            key = (alias["tier"], alias["product_id"])
            existing = products.get(key)
            if existing is not None and existing["confidence"] >= confidence:
                continue

            reasons = []
            band = _band(confidence)
            if band == "low":
                reasons.append("weak text similarity to this product")
            elif band == "medium":
                reasons.append("moderate text similarity, confirm the name")
            if line_strengths and not strength_confirmed:
                reasons.append("the strength on the line does not match this product")
            if line_forms and not form_confirmed:
                reasons.append("the dosage form on the line does not match this product")

            products[key] = {
                "tier": alias["tier"],
                "product_id": alias["product_id"],
                "brand_name": product["name"],
                "generic_name": ", ".join(product["generic_names"]) or None,
                "generic_names": product["generic_names"],
                "dosage_form": product["form_name"],
                "dosage_form_code": product["form_code"],
                "strength": product["strength_text"],
                "manufacturer": product["manufacturer"],
                "has_composition": bool(product["has_composition"]),
                "score": round(score, 3),
                "confidence": confidence,
                "adjusted": round(adjusted, 4),
                "coverage": round(coverage, 3),
                "name_strength_confirmed": name_strength_confirmed,
                "band": band,
                "matched_on": alias["kind"],
                "match_type": kind,
                "matched_text": folded_span,
                "strength_confirmed": strength_confirmed,
                "form_confirmed": form_confirmed,
                "needs_review": bool(reasons),
                "review_reason": "; ".join(reasons) if reasons else "",
            }

        ordered = sorted(
            products.values(),
            key=lambda item: (
                -item["confidence"],
                -item["adjusted"],
                _FORM_ORDER.get(item["dosage_form_code"], 20),
                not item["has_composition"],
                item["tier"] != "community",
                item["brand_name"],
                item["strength"] or "",
            ),
        )

        # Registry rows repeat the same brand, form and strength once per pack
        # size; one line should not show the same product five times.
        collapsed: list[dict] = []
        seen_products: set[tuple] = set()
        for item in ordered:
            key = (item["tier"], item["brand_name"], item["dosage_form"], item["strength"])
            if key in seen_products:
                continue
            seen_products.add(key)
            collapsed.append(item)

        candidate = collapsed[0]
        needs_review = candidate["needs_review"]
        review_reason = candidate["review_reason"]
        if len(collapsed) > 1:
            runner_up = collapsed[1]
            # A sibling row of the same family ("CONGESTAL" against "CONGESTAL DAY",
            # "Telfast 180 mg" against "Telfast") is not an ambiguity worth a flag.
            # A different drug family that is just as close is.
            candidate_family = (normalize.name_tokens(candidate["brand_name"] or "") or [""])[0]
            runner_family = (normalize.name_tokens(runner_up["brand_name"] or "") or [""])[0]
            different_brand = runner_family != candidate_family
            if different_brand and candidate["adjusted"] - runner_up["adjusted"] < AMBIGUITY_GAP:
                needs_review = True
                review_reason = "; ".join(
                    part
                    for part in (review_reason, f"{runner_up['brand_name']} is almost as close")
                    if part
                )
        return {
            "raw_line": raw,
            "candidate": candidate,
            "alternatives": collapsed[1:limit],
            "score": candidate["score"],
            "band": candidate["band"],
            "needs_review": needs_review,
            "review_reason": review_reason,
        }


_INDEX_CACHE: dict[str, MedicineIndex] = {}
_INDEX_LOCK = threading.Lock()


def get_index(db_path: str | None = None) -> MedicineIndex:
    """Shared index per database file (built once per process)."""
    path = os.path.abspath(db_path or DEFAULT_DB_PATH)
    with _INDEX_LOCK:
        index = _INDEX_CACHE.get(path)
        if index is None:
            index = MedicineIndex(path)
            _INDEX_CACHE[path] = index
        return index
