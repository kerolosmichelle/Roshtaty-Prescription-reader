"""التحقق من قاعدة الأدوية المصرية (القسم 7 من المواصفات).

دور القاعدة واحد: تقول الاسم اللي اتقرا ده موجود في مصر ولا لأ، وإيه شكله
وتركيزاته المتاحة. مش بتدرب الموديل، ومش بتصحح الاسم من غير اتفاق، وممنوع
تستبدل الاسم المقروء باقتراح من غير ما المستخدم يضغط عليه.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from app.core.normalize import (
    field_key,
    form_from_raw,
    is_prefix_family,
    name_key,
    normalize_form,
    similarity,
)

# حدود المطابقة (القسم 7)
EXACT_SCORE = 1.00
BRAND_FAMILY_SCORE = 0.90
FUZZY_MIN = 0.86
AUTO_ACCEPT = 0.92
STRENGTH_BONUS = 0.03
FORM_BONUS = 0.03
SUGGESTION_MIN = 0.70
MAX_CANDIDATES = 5

# الوحدات المسموحة لكل شكل دوائي
_FORM_UNITS = {
    "Tab": {"mg", "g", "gm", "mcg", "iu", "%"},
    "Cap": {"mg", "g", "gm", "mcg", "iu"},
    "Syr": {"mg", "mg/ml", "mg/5ml", "g", "%"},
    "Susp": {"mg", "mg/ml", "mg/5ml", "g", "%"},
    "Oint": {"%", "mg/g", "g"},
    "Creme": {"%", "mg/g", "g"},
    "Drops": {"%", "mg/ml", "iu"},
    "Inj": {"mg", "mg/ml", "g", "iu"},
    "Supp": {"mg", "g", "gm"},
    "Inh": {"mcg", "mg", "iu"},
}

_UNIT_WORDS = {
    "ميكروجرام": "mcg",
    "مليجرام": "mg",
    "ملجم": "mg",
    "مجم": "mg",
    "جرامات": "g",
    "جرام": "g",
    "جم": "g",
    "مليلتر": "ml",
    "مل": "ml",
    "وحدة دولية": "iu",
    "وحدة": "iu",
    "وحده": "iu",
}

_STRENGTH_RE = re.compile(
    r"^\s*(\d+(?:[.,]\d+)?)\s*(mcg|mg|gm|g|iu|%|units?)\s*(?:/\s*(\d+(?:[.,]\d+)?)?\s*(ml|g|gm|dose|puff)?)?\s*$",
    re.IGNORECASE,
)

# حدود المنطقية: صفر أو رقم ضخم معناه خطأ قراءة مش دواء
MAX_SANE_STRENGTH_MG = 20000.0


@dataclass(frozen=True)
class Product:
    tier: str
    product_id: int
    name: str
    name_key: str
    strength: str
    form_code: str
    form_raw: str
    ingredients: str | None

    def as_dict(self) -> dict:
        return {
            "tier": self.tier,
            "name": self.name,
            "strength": self.strength,
            "form": self.form_code,
            "ingredients": self.ingredients,
        }


@dataclass
class Match:
    kind: str | None = None
    score: float = 0.0
    auto_accept: bool = False
    needs_review: bool = False
    canonical_name: str = ""
    product: Product | None = None
    candidates: list[dict] = field(default_factory=list)
    ambiguous: bool = False


@dataclass
class StrengthCheck:
    value: float | None = None
    unit: str = ""
    ok: bool = True
    note: str = ""


@dataclass
class FormCheck:
    written: str = ""
    db_form: str = ""
    ok: bool = True
    note: str = ""


class MedicineDB:
    """بتقرا الملف اللي المشروع بيملكه (MEDS_DB_PATH) وبتفتحه للقراءة بس."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        if not self.path.exists():
            raise FileNotFoundError(
                f"medicine database not found: {self.path}. "
                "شغّل: python scripts/build_db.py"
            )
        self.products: list[Product] = []
        self.by_key: dict[str, list[Product]] = {}
        self._load()

    def _load(self) -> None:
        connection = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True)
        try:
            rows = connection.execute(
                "SELECT tier, id, name, name_key, strength, form_code, form_raw, ingredients "
                "FROM v_rx_products"
            ).fetchall()
        finally:
            connection.close()
        for tier, pid, name, key, strength, form_code, form_raw, ingredients in rows:
            product = Product(
                tier=tier or "",
                product_id=int(pid),
                name=name or "",
                name_key=key or name_key(name or ""),
                strength=strength or "",
                form_code=form_code or "",
                form_raw=form_raw or "",
                ingredients=ingredients,
            )
            self.products.append(product)
            self.by_key.setdefault(product.name_key, []).append(product)

    @property
    def size(self) -> int:
        return len(self.products)

    def data_gaps(self) -> list[str]:
        connection = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True)
        try:
            return [r[0] for r in connection.execute("SELECT note FROM rx_data_gaps")]
        except sqlite3.Error:
            return []
        finally:
            connection.close()

    # --- المطابقة ---
    def _strength_matches(self, written: str, product: Product) -> bool:
        if not written.strip() or not product.strength.strip():
            return False
        return field_key(written) == field_key(product.strength)

    def _form_matches(self, written: str, product: Product) -> bool:
        code = normalize_form(written)
        return bool(code) and code == product.form_code

    def lookup(self, name: str, strength: str = "", form: str = "") -> Match:
        key = name_key(name)
        if not key:
            return Match()

        scored: dict[int, tuple[float, str, Product]] = {}

        def add(product: Product, score: float, kind: str) -> None:
            bonus = 0.0
            if self._strength_matches(strength, product):
                bonus += STRENGTH_BONUS
            if self._form_matches(form, product):
                bonus += FORM_BONUS
            total = min(1.0, score + bonus)
            current = scored.get(id(product))
            if current is None or total > current[0]:
                scored[id(product)] = (total, kind, product)

        for product in self.by_key.get(key, []):
            add(product, EXACT_SCORE, "exact")

        for product in self.products:
            if product.name_key == key:
                continue
            if is_prefix_family(key, product.name_key):
                add(product, BRAND_FAMILY_SCORE, "brand_family")

        # fuzzy: بنفلتر قبل حساب المسافة عشان القاعدة الكبيرة تفضل سريعة
        for product in self.products:
            other = product.name_key
            if not other or other == key:
                continue
            if abs(len(other) - len(key)) > 3:
                continue
            if other[:1] != key[:1]:
                continue
            score = similarity(key, other)
            if score >= FUZZY_MIN:
                add(product, min(0.99, score), "fuzzy")

        if not scored:
            return self._suggestions(key)

        # الطبقة المجتمعية أولا عند التعادل، لأنها اللي فيها التركيب
        ranked = sorted(
            scored.values(),
            key=lambda item: (-item[0], 0 if item[2].tier == "community" else 1, item[2].name),
        )
        best_score, best_kind, best_product = ranked[0]

        candidates: list[dict] = []
        seen: set[tuple[str, str, str]] = set()
        for score, kind, product in ranked:
            fingerprint = (product.name_key, product.strength, product.form_code)
            if fingerprint in seen:
                continue
            seen.add(fingerprint)
            candidates.append(
                {
                    "name": product.name,
                    "tier": product.tier,
                    "strength": product.strength,
                    "form": product.form_code,
                    "ingredients": product.ingredients,
                    "score": round(score, 3),
                    "match": kind,
                }
            )
            if len(candidates) >= MAX_CANDIDATES:
                break

        # «فيه أكتر من احتمال» بس لما يكون فيه اسمين مختلفين بنفس الدرجة،
        # مش لما نفس المنتج موجود في الطبقتين
        top_keys = {
            product.name_key
            for score, _kind, product in ranked
            if abs(score - best_score) < 1e-9
        }
        ambiguous = len(top_keys) > 1
        return Match(
            kind=best_kind,
            score=round(best_score, 3),
            auto_accept=best_score >= AUTO_ACCEPT,
            needs_review=FUZZY_MIN <= best_score < AUTO_ACCEPT,
            canonical_name=best_product.name,
            product=best_product,
            candidates=candidates,
            ambiguous=ambiguous,
        )

    def _suggestions(self, key: str) -> Match:
        """الاسم مش موجود: أقرب ٣ أسماء بشرط تشابه ≥ 0.70، كاقتراح بس."""
        scored: list[tuple[float, Product]] = []
        for product in self.products:
            other = product.name_key
            if not other:
                continue
            if abs(len(other) - len(key)) > 4:
                continue
            score = similarity(key, other)
            if score >= SUGGESTION_MIN:
                scored.append((score, product))
        scored.sort(key=lambda item: -item[0])
        seen_keys: set[str] = set()
        candidates = []
        for score, product in scored:
            if product.name_key in seen_keys:
                continue
            seen_keys.add(product.name_key)
            candidates.append(
                {
                    "name": product.name,
                    "tier": product.tier,
                    "strength": product.strength,
                    "form": product.form_code,
                    "ingredients": product.ingredients,
                    "score": round(score, 3),
                    "match": "suggestion",
                }
            )
            if len(candidates) >= 3:
                break
        return Match(kind=None, score=0.0, candidates=candidates)


def parse_strength(text: str) -> StrengthCheck:
    """التركيز بيتفكك لرقم + وحدة. صفر أو رقم ضخم = خطأ قراءة."""
    raw = (text or "").strip()
    if not raw:
        return StrengthCheck(value=None, unit="", ok=True, note="التركيز مش مكتوب")
    cleaned = (
        raw.replace("٠", "0").replace("١", "1").replace("٢", "2").replace("٣", "3")
        .replace("٤", "4").replace("٥", "5").replace("٦", "6").replace("٧", "7")
        .replace("٨", "8").replace("٩", "9").replace(",", ".")
    )
    for word, unit in sorted(_UNIT_WORDS.items(), key=lambda item: -len(item[0])):
        cleaned = cleaned.replace(word, f" {unit} ")
    cleaned = cleaned.replace("٪", "%")
    compact = cleaned.replace(" ", "").replace("MG/5ML", "mg/5ml")
    match = _STRENGTH_RE.match(compact) or _STRENGTH_RE.match(cleaned)
    if not match:
        # مش قادرين نفككه: بنسجله ومش بنغيّر الاسم
        return StrengthCheck(value=None, unit="", ok=True, note="التركيز مش مقروء بشكل واضح")
    value = float(match.group(1))
    unit = (match.group(2) or "").lower()
    if match.group(4):
        unit = f"{unit}/{match.group(3) or ''}{match.group(4)}".lower()
    if value <= 0:
        return StrengthCheck(value=value, unit=unit, ok=False, note="تركيز صفر: خطأ قراءة")
    mg_equivalent = value * 1000 if unit in {"g", "gm"} else value
    if unit in {"mg", "g", "gm", "mcg"} and mg_equivalent > MAX_SANE_STRENGTH_MG:
        return StrengthCheck(value=value, unit=unit, ok=False, note="التركيز رقم مش منطقي: خطأ قراءة")
    return StrengthCheck(value=value, unit=unit, ok=True, note="")


def check_strength_unit(strength: str, form_code: str) -> StrengthCheck:
    parsed = parse_strength(strength)
    if not parsed.ok or not parsed.unit or not form_code:
        return parsed
    allowed = _FORM_UNITS.get(form_code)
    if allowed and parsed.unit not in allowed:
        return StrengthCheck(
            value=parsed.value,
            unit=parsed.unit,
            ok=False,
            note=f"الوحدة {parsed.unit} مش مناسبة للشكل {form_code}",
        )
    return parsed


def check_form(written: str, product: Product | None) -> FormCheck:
    code = normalize_form(written)
    if not written.strip():
        return FormCheck(written="", db_form=product.form_code if product else "", ok=True)
    if product is None:
        return FormCheck(written=code or written, db_form="", ok=True)
    return FormCheck(
        written=code or written,
        db_form=product.form_code,
        ok=(code == product.form_code) if code else True,
        note="" if (code == product.form_code or not code) else "الشكل المكتوب مختلف عن القاعدة",
    )


def validate_medicine(row_name: str, strength: str, form: str, db: MedicineDB) -> dict:
    """حالة التحقق اللي بتتعرض جنب كل اسم في الجدول."""
    strength_check = check_strength_unit(strength, normalize_form(form))
    if not strength_check.ok and "خطأ قراءة" in strength_check.note:
        return {
            "status": "reading_error",
            "note": strength_check.note,
            "match": None,
            "candidates": [],
            "ambiguous": False,
            "strength": {"value": strength_check.value, "unit": strength_check.unit, "ok": False,
                         "note": strength_check.note},
            "form": {"written": normalize_form(form), "db": "", "ok": True, "note": ""},
        }

    match = db.lookup(row_name, strength, form)
    form_check = check_form(form, match.product)

    if match.kind is None:
        status = "not_in_db"
        note = "مش موجود في القاعدة: الاسم بيتكتب زي ما القراءات اتفقت عليه"
    elif match.auto_accept:
        status = "in_db"
        note = "موجود في القاعدة" if match.kind == "exact" else "موجود، عيلة الاسم"
    else:
        status = "review"
        note = "قريب، راجع الاسم"

    if match.ambiguous:
        note = f"{note} · فيه أكتر من احتمال"
    if not form_check.ok:
        note = f"{note} · الشكل مختلف عن القاعدة"

    return {
        "status": status,
        "note": note,
        "match": {
            "kind": match.kind,
            "score": match.score,
            "canonical_name": match.canonical_name or None,
            "auto_accept": match.auto_accept,
        },
        "candidates": match.candidates,
        "ambiguous": match.ambiguous,
        "strength": {
            "value": strength_check.value,
            "unit": strength_check.unit,
            "ok": strength_check.ok,
            "note": strength_check.note,
        },
        "form": {
            "written": form_check.written,
            "db": form_check.db_form,
            "ok": form_check.ok,
            "note": form_check.note,
        },
    }


def display_name(row_name: str, validation: dict) -> str:
    """الاسم اللي بيتعرض: الاسم القياسي لو المطابقة مؤكدة، وإلا الاسم المقروء.

    ممنوع نستبدل الاسم المقروء باقتراح من غير ما المستخدم يضغط عليه.
    """
    match = validation.get("match") or {}
    if validation["status"] == "in_db" and match.get("canonical_name"):
        return match["canonical_name"]
    return row_name
