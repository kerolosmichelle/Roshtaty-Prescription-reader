"""Flag medicines on one prescription that the database says should not mix.

Two sources are used, both already in data/roshtaty_medicines.db:

    rx_pairs_avoid    ingredient pairs from FDA label *contraindications*
    rx_pairs_caution  ingredient pairs from FDA label *drug interactions*

Plus two structural checks that need no label text: the same active ingredient
appearing twice, and two antibiotics on one prescription (the case he asked
for).

Nothing here is a prescribing decision. Every finding carries the label quote
it came from, the label section, the retrieval date and the URL it was read
from, and every finding is marked review-only for the pharmacist.
"""

from __future__ import annotations

import os
import sqlite3
import threading

from .fuzzy_match import DEFAULT_DB_PATH, MedicineIndex, get_index

# Drug classes the database uses for systemic antibiotics.
SYSTEMIC_ANTIBIOTIC_CLASSES = {"antibiotic", "antibiotic/antiprotozoal"}

REVIEW_ONLY = (
    "Label text for review, not a prescribing authority. The pharmacist checks "
    "the original prescription and the patient before anything is changed."
)


def _pair_key(a: int, b: int) -> tuple[int, int]:
    return (a, b) if a <= b else (b, a)


class InteractionEngine:
    """Read-only pair checks over the label-derived interaction tables."""

    def __init__(self, index: MedicineIndex | None = None, db_path: str | None = None):
        self.index = index or get_index(db_path)
        self.db_path = os.path.abspath(db_path or self.index.db_path or DEFAULT_DB_PATH)
        self._lock = threading.Lock()
        self._connection: sqlite3.Connection | None = None
        self._avoid: dict[tuple[int, int], dict] | None = None
        self._caution: dict[tuple[int, int], dict] | None = None

    # -- data --------------------------------------------------------------

    def _connect(self) -> sqlite3.Connection:
        if self._connection is None:
            uri = "file:" + self.db_path.replace("?", "%3f") + "?mode=ro"
            connection = sqlite3.connect(uri, uri=True, check_same_thread=False)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA query_only = ON")
            self._connection = connection
        return self._connection

    def _load_pairs(self) -> None:
        with self._lock:
            if self._avoid is not None:
                return
            connection = self._connect()
            avoid: dict[tuple[int, int], dict] = {}
            caution: dict[tuple[int, int], dict] = {}

            for table, target in (("rx_pairs_avoid", avoid), ("rx_pairs_caution", caution)):
                for row in connection.execute(f"SELECT * FROM {table}"):
                    item = dict(row)
                    key = _pair_key(item["label_ingredient_id"], item["named_ingredient_id"])
                    target.setdefault(key, item)

            self._avoid = avoid
            self._caution = caution

    def pair_counts(self) -> dict:
        self._load_pairs()
        return {"avoid": len(self._avoid or {}), "caution": len(self._caution or {})}

    # -- checks ------------------------------------------------------------

    @staticmethod
    def _medicine_label(item: dict) -> dict:
        candidate = item.get("candidate") or {}
        return {
            "line_index": item.get("line_index"),
            "raw_line": item.get("raw_line", ""),
            "brand_name": candidate.get("brand_name"),
            "strength": candidate.get("strength"),
            "dosage_form": candidate.get("dosage_form"),
            "tier": candidate.get("tier"),
            "product_id": candidate.get("product_id"),
            "confidence": candidate.get("confidence"),
            "band": candidate.get("band"),
        }

    def _label_finding(self, rule: str, severity: str, pair: dict, med_a: dict, med_b: dict,
                       ingredient_a: dict, ingredient_b: dict) -> dict:
        section = pair.get("label_section")
        flag = pair.get("context_flag")
        name_a, name_b = ingredient_a["name"], ingredient_b["name"]
        # The medicine whose own label documents the pair is the one a pharmacist
        # would look at first when a swap is being considered.
        label_owner, named = (
            (med_a, med_b) if ingredient_a["id"] == pair.get("label_ingredient_id")
            else (med_b, med_a)
        )
        if rule == "label_avoid":
            title = f"Label contraindication: {name_a} with {name_b}"
            message = (
                f"The FDA label for {pair.get('generic_a')} lists {pair.get('generic_b')} "
                f"under contraindications. Both are on this prescription. Check the pair "
                f"before dispensing."
            )
        else:
            title = f"Label interaction: {name_a} with {name_b}"
            message = (
                f"The FDA label for {pair.get('generic_a')} lists an interaction with "
                f"{pair.get('generic_b')}. Both are on this prescription. Check the pair "
                f"before dispensing."
            )
        if flag:
            message += f" Label note: {flag.replace('_', ' ')}."
        return {
            "rule": rule,
            "severity": severity,
            "title": title,
            "message": message,
            "medicines": [med_a, med_b],
            "ingredients": [name_a, name_b],
            "roles": {"label_owner": label_owner, "named": named},
            "review_only": True,
            "evidence": {
                "table": "rx_pairs_avoid" if rule == "label_avoid" else "rx_pairs_caution",
                "label_section": section,
                "label_quote": pair.get("quote"),
                "label_set_id": pair.get("label_set_id"),
                "label_effective_time": pair.get("label_effective_time"),
                "context_flag": flag,
                "retrieved_date": pair.get("retrieved_date"),
                "source_url": pair.get("query_url"),
            },
        }

    @staticmethod
    def _add_medicine(finding: dict, medicine: dict) -> None:
        """Add a medicine to a finding once, keyed by the product row it is."""
        key = (medicine.get("tier"), medicine.get("product_id"))
        for existing in finding["medicines"]:
            if (existing.get("tier"), existing.get("product_id")) == key:
                return
        finding["medicines"].append(medicine)

    def check(self, picked: list[dict]) -> dict:
        """Check every pair of picked medicines. Returns findings and gaps."""
        self._load_pairs()
        findings: list[dict] = []
        unchecked: list[dict] = []
        seen: set[tuple] = set()
        # One finding per rule and per pair of active ingredients. The same drug
        # can sit on two lines under two product rows ("Ciproxin" and
        # "Ciprofloxacin"), and that is one conflict to review, not two.
        by_ingredient_pair: dict[tuple, dict] = {}

        prepared = []
        for item in picked:
            candidate = item.get("candidate")
            if not candidate:
                continue
            ingredients = self.index.ingredients(candidate["tier"], candidate["product_id"])
            prepared.append({"item": item, "candidate": candidate, "ingredients": ingredients})
            if not ingredients:
                unchecked.append(
                    {
                        **self._medicine_label(item),
                        "reason": (
                            "the database has no ingredient list for this product, "
                            "so no interaction check was possible"
                        ),
                    }
                )

        # Same active ingredient twice.
        ingredient_owners: dict[int, list[dict]] = {}
        for entry in prepared:
            for ingredient in entry["ingredients"]:
                ingredient_owners.setdefault(ingredient["id"], []).append(entry)
        for ingredient_id, owners in ingredient_owners.items():
            products = {(entry["candidate"]["tier"], entry["candidate"]["product_id"]) for entry in owners}
            if len(products) < 2:
                continue
            name = owners[0]["ingredients"][0]["name"]
            key = ("same_ingredient", ingredient_id, frozenset(products))
            if key in seen:
                continue
            seen.add(key)
            findings.append(
                {
                    "rule": "same_ingredient",
                    "severity": "medium",
                    "title": f"The same active ingredient is on the prescription twice: {name}",
                    "message": (
                        f"Both products contain {name}. This is a duplicate-therapy prompt "
                        f"from the database composition, not a judgement about the prescription."
                    ),
                    "medicines": [self._medicine_label(entry["item"]) for entry in owners],
                    "ingredients": [name],
                    "review_only": True,
                    "evidence": {"table": "rx_medicine_ingredients", "label_section": None,
                                 "label_quote": None, "retrieved_date": None, "source_url": None},
                }
            )

        # Two antibiotics on one prescription.
        antibiotic_entries: dict[tuple[str, int], dict] = {}
        for entry in prepared:
            for ingredient in entry["ingredients"]:
                if (ingredient.get("drug_class") or "").strip().lower() in SYSTEMIC_ANTIBIOTIC_CLASSES:
                    antibiotic_entries[(entry["candidate"]["tier"], entry["candidate"]["product_id"])] = entry
                    break
        if len(antibiotic_entries) >= 2:
            entries = list(antibiotic_entries.values())
            names = [entry["candidate"]["brand_name"] for entry in entries]
            ingredients = sorted(
                {
                    ingredient["name"]
                    for entry in entries
                    for ingredient in entry["ingredients"]
                    if (ingredient.get("drug_class") or "").strip().lower() in SYSTEMIC_ANTIBIOTIC_CLASSES
                }
            )
            findings.append(
                {
                    "rule": "two_antibiotics",
                    "severity": "high",
                    "title": "Two antibiotics on the same prescription",
                    "message": (
                        f"The database classes {', '.join(names)} as systemic antibiotics "
                        f"({', '.join(ingredients)}). Two antibiotics at once is worth a "
                        f"pharmacist check before dispensing. This is a duplicate-therapy "
                        f"prompt from the drug_class field, not a judgement about the case."
                    ),
                    "medicines": [self._medicine_label(entry["item"]) for entry in entries],
                    "ingredients": ingredients,
                    "review_only": True,
                    "evidence": {"table": "rx_ingredients.drug_class", "label_section": None,
                                 "label_quote": None, "retrieved_date": None, "source_url": None},
                }
            )

        # Label pairs, every combination of two picked medicines.
        for first in range(len(prepared)):
            for second in range(first + 1, len(prepared)):
                left, right = prepared[first], prepared[second]
                left_key = (left["candidate"]["tier"], left["candidate"]["product_id"])
                right_key = (right["candidate"]["tier"], right["candidate"]["product_id"])
                if left_key == right_key:
                    continue
                for ingredient_a in left["ingredients"]:
                    for ingredient_b in right["ingredients"]:
                        if ingredient_a["id"] == ingredient_b["id"]:
                            continue
                        key = _pair_key(ingredient_a["id"], ingredient_b["id"])
                        for rule, table, severity in (
                            ("label_avoid", self._avoid or {}, "high"),
                            ("label_caution", self._caution or {}, "medium"),
                        ):
                            pair = table.get(key)
                            if not pair:
                                continue
                            # A context flag means the label wording is narrower
                            # than a plain contraindication, so it is a review item.
                            effective = "medium" if pair.get("context_flag") else severity
                            left_label = self._medicine_label(left["item"])
                            right_label = self._medicine_label(right["item"])
                            dedupe = (rule, key)
                            existing = by_ingredient_pair.get(dedupe)
                            if existing is not None:
                                self._add_medicine(existing, left_label)
                                self._add_medicine(existing, right_label)
                                continue
                            finding = self._label_finding(
                                rule,
                                effective,
                                pair,
                                left_label,
                                right_label,
                                ingredient_a,
                                ingredient_b,
                            )
                            by_ingredient_pair[dedupe] = finding
                            findings.append(finding)

        order = {"high": 0, "medium": 1, "low": 2}
        findings.sort(key=lambda item: (order.get(item["severity"], 3), item["rule"]))
        return {
            "findings": findings,
            "unchecked": unchecked,
            "checked_medicines": len(prepared),
            "disclaimer": REVIEW_ONLY,
        }


_ENGINE_CACHE: dict[str, InteractionEngine] = {}
_ENGINE_LOCK = threading.Lock()


def get_engine(db_path: str | None = None) -> InteractionEngine:
    path = os.path.abspath(db_path or DEFAULT_DB_PATH)
    with _ENGINE_LOCK:
        engine = _ENGINE_CACHE.get(path)
        if engine is None:
            engine = InteractionEngine(db_path=path)
            _ENGINE_CACHE[path] = engine
        return engine
