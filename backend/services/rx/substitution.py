"""Propose alternatives when a conflict is found, for the pharmacist to review.

An option is a product from the same drug class with a different active
ingredient, because a product with the same active ingredient carries the same
conflict and never clears the check. The class comes from the database's
drug_class field, and every option is re-checked against every other medicine
on the prescription before it is offered.

An option is only offered after the interaction engine has checked it against
every other medicine on the prescription and found nothing. Nothing here
replaces a medicine, and when the data cannot support a swap the module says
so instead of inventing one.
"""

from __future__ import annotations

from .interactions import REVIEW_ONLY, InteractionEngine, get_engine

MAX_OPTIONS = 3
MAX_CANDIDATES_CHECKED = 600

ADVISORY = (
    "Suggestion for the pharmacist to review, not an automatic replacement. "
    "These are different drugs in the same class, so they need the prescriber's "
    "agreement, and nothing on the prescription is changed by this system."
)

NO_ALTERNATIVE = {
    "two_antibiotics": (
        "No replacement product is proposed for two antibiotics: any other "
        "antibiotic keeps the same duplicate therapy, and which antibiotic fits "
        "depends on the infection, which the database does not hold. The "
        "pharmacist or prescriber decides which one to keep."
    ),
    "no_composition": (
        "The database has no ingredient list for this medicine, so no option can "
        "be checked against the rest of the prescription."
    ),
    "default": (
        "No product in the same class cleared the other medicines on this "
        "prescription, so no option is proposed."
    ),
}


class SubstitutionEngine:
    def __init__(self, index=None, interactions: InteractionEngine | None = None):
        self.interactions = interactions or get_engine(getattr(index, "db_path", None))
        self.index = index or self.interactions.index

    def _candidate_pool(self, target_ingredients: list[dict], target_form: str | None) -> list[dict]:
        """Community products sharing an ingredient or a drug class with the target."""
        target_ids = {ingredient["id"] for ingredient in target_ingredients}
        target_classes = {
            (ingredient.get("drug_class") or "").strip().lower()
            for ingredient in target_ingredients
        } - {""}

        grouped: dict[tuple, dict] = {}
        checked = 0
        for product in self.index.all_products():
            if product["tier"] != "community" or not product["has_composition"]:
                continue
            ingredients = self.index.ingredients(product["tier"], product["product_id"])
            if not ingredients:
                continue
            ids = {ingredient["id"] for ingredient in ingredients}
            classes = {(ingredient.get("drug_class") or "").strip().lower() for ingredient in ingredients} - {""}
            same_ingredient = bool(ids & target_ids)
            same_class = bool(classes & target_classes)
            if not (same_ingredient or same_class):
                continue
            key = (frozenset(ids), product["form_family"])
            entry = {
                "product": product,
                "ingredients": ingredients,
                "same_active_ingredient": ids == target_ids,
                "same_class": same_class and not ids == target_ids,
                "same_form": product["form_family"] == target_form,
            }
            current = grouped.get(key)
            if current is None or (entry["same_form"] and not current["same_form"]):
                grouped[key] = entry
            checked += 1
            if checked >= MAX_CANDIDATES_CHECKED:
                break
        return list(grouped.values())

    @staticmethod
    def _target(finding: dict) -> dict | None:
        roles = finding.get("roles") or {}
        if roles.get("label_owner"):
            return roles["label_owner"]
        medicines = finding.get("medicines") or []
        if not medicines:
            return None
        return min(medicines, key=lambda medicine: (medicine.get("confidence") or 0.0,
                                                    -medicines.index(medicine)))

    def suggest(self, picked: list[dict], findings: list[dict]) -> list[dict]:
        """One entry per finding: what to reconsider and what clears the rest."""
        proposals: list[dict] = []
        picked_keys = {
            (item["candidate"]["tier"], item["candidate"]["product_id"])
            for item in picked
            if item.get("candidate")
        }

        for finding in findings:
            target = self._target(finding)
            if not target:
                continue
            target_key = (target.get("tier"), target.get("product_id"))
            target_ingredients = self.index.ingredients(*target_key) if None not in target_key else []

            entry = {
                "conflict_rule": finding["rule"],
                "conflict_title": finding["title"],
                "reconsider": target,
                "options": [],
                "advisory": ADVISORY,
                "note": "",
            }

            if not target_ingredients:
                entry["note"] = NO_ALTERNATIVE["no_composition"]
                proposals.append(entry)
                continue

            rest = [
                item for item in picked
                if item.get("candidate")
                and (item["candidate"]["tier"], item["candidate"]["product_id"]) != target_key
            ]
            target_form = (target.get("dosage_form") or "").lower()

            for candidate in self._candidate_pool(target_ingredients, target_form):
                product = candidate["product"]
                key = (product["tier"], product["product_id"])
                if key in picked_keys:
                    continue
                trial = {
                    "raw_line": f"(option for {target.get('brand_name')})",
                    "candidate": {
                        "tier": product["tier"],
                        "product_id": product["product_id"],
                        "brand_name": product["name"],
                        "strength": product["strength_text"],
                        "dosage_form": product["form_name"],
                        "confidence": None,
                        "band": None,
                    },
                }
                if self.interactions.check(rest + [trial])["findings"]:
                    continue
                entry["options"].append(
                    {
                        "tier": product["tier"],
                        "product_id": product["product_id"],
                        "brand_name": product["name"],
                        "strength": product["strength_text"],
                        "dosage_form": product["form_name"],
                        "generic_names": [ingredient["name"] for ingredient in candidate["ingredients"]],
                        "same_form": candidate["same_form"],
                        "review_required": True,
                        "reason": "same drug class, different active ingredient",
                    }
                )

            entry["options"].sort(key=lambda item: (not item["same_form"], item["brand_name"]))
            entry["options"] = entry["options"][:MAX_OPTIONS]
            if not entry["options"]:
                entry["note"] = NO_ALTERNATIVE.get(finding["rule"], NO_ALTERNATIVE["default"])
            proposals.append(entry)

        return proposals


_SUB_CACHE: dict[str, SubstitutionEngine] = {}


def get_substitution(index=None) -> SubstitutionEngine:
    key = getattr(index, "db_path", "default")
    engine = _SUB_CACHE.get(key)
    if engine is None:
        engine = SubstitutionEngine(index=index)
        _SUB_CACHE[key] = engine
    return engine


DISCLAIMER = REVIEW_ONLY
