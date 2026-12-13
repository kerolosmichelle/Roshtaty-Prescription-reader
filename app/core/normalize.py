"""التطبيع (القسم 6 و7 من المواصفات).

اتنين بيتخزّنوا دايمًا: الاسم المعروض زي ما هو، والمفتاح المطبع (name_key)
اللي بيتقارن بيه. التطبيع مش بيحاول يفهم الاسم، بيشيل الفروق اللي مش معنى:
حالة الحروف، الترقيم، المسافات، كلمات الشكل والجرعة، وعلامات العلبة.
"""

from __future__ import annotations

import re
import unicodedata

from app.contract import FORM_CODES

# --- كلمات الشكل والجرعة اللي بتتشال من الاسم ---
DOSE_WORDS = {
    "TAB", "TABS", "TABLET", "TABLETS",
    "CAP", "CAPS", "CAPSULE", "CAPSULES",
    "SYR", "SYRUP",
    "SUSP", "SUSPENSION",
    "OINT", "OINTMENT",
    "CREME", "CREAM",
    "DROPS", "DROP",
    "INJ", "INJECTION",
    "SUPP", "SUPPOSITORY",
    "INH", "INHALER",
    "MG", "ML", "GM", "G", "MCG", "IU", "UNITS", "UNIT",
    "XR", "SR", "MR",
    # عربي: كلمات الشكل والجرعة اللي بتتكتب على الروشتة
    "جم", "جرام", "مل", "مجم", "ملجم", "ميكروجرام", "وحده", "وحدة",
    "اقراص", "قرص", "كبسولات", "كبسوله", "كبسولة", "شراب", "معلق",
    "مرهم", "كريم", "قطره", "قطرة", "حقن", "امبول", "لبوس", "بخاخ", "لبوس",
}

# علامات العلبة زي "20 TAB" أو "125ML"
_PACK = re.compile(r"\b\d+\s*(?:TAB|TABS|CAP|CAPS|ML|MG|GM|G|MCG|IU)\b")
_NON_WORD = re.compile(r"[^\w\s\u0600-\u06FF]+", re.UNICODE)
_SPACES = re.compile(r"\s+")

_AR_DIACRITICS = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED]")
_TATWEEL = "\u0640"
_AR_DIGITS = {ord(c): str(i) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩")}
_AR_DIGITS.update({ord(c): str(i) for i, c in enumerate("۰۱۲۳۴۵۶۷۸۹")})


def fold_arabic(text: str) -> str:
    """أ إ آ ← ا، ى ← ي، ة ← ه، ڤ ← ف، شيل التشكيل والتطويل."""
    text = _AR_DIACRITICS.sub("", text)
    text = text.replace(_TATWEEL, "")
    for src, dst in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ٱ", "ا"),
                     ("ى", "ي"), ("ئ", "ي"), ("ة", "ه"), ("ڤ", "ف")):
        text = text.replace(src, dst)
    return text


def ascii_digits(text: str) -> str:
    """الأرقام الهندية (٠١٢) والعربية (۰۱۲) بتتحول لأرقام عادية."""
    return text.translate(_AR_DIGITS)


def _strip_al(text: str) -> str:
    """«ال» في أول الاسم بتتشال لو الاسم طويل، مش في كلمة قصيرة زي «الا». """
    if text.startswith("ال") and len(text) > 4:
        return text[2:]
    return text


def name_key(text: str) -> str:
    """المفتاح المطبع للاسم اللي بيتقارن بيه (لاتيني وعربي في نفس الدالة)."""
    if not text:
        return ""
    out = unicodedata.normalize("NFKC", text)
    out = fold_arabic(out)
    out = ascii_digits(out).upper()
    out = _PACK.sub(" ", out)
    out = _NON_WORD.sub(" ", out)
    tokens = [t for t in _SPACES.split(out) if t]
    kept = [t for t in tokens if t not in DOSE_WORDS and not t.isdigit()]
    # الاسم بيتقارن كـ 1-3 كلمات، عشان «AUGMENTIN 1 GM TAB» يطابق «AUGMENTIN»
    kept = kept[:3]
    if not kept:
        kept = tokens[:3]
    return " ".join(_strip_al(t) for t in kept).strip()


def field_key(text: str) -> str:
    """تطبيع خفيف للخانات (تركيز، جرعة، تكرار، مدة) عشان المقارنة تبقى ممكنة."""
    if not text:
        return ""
    out = unicodedata.normalize("NFKC", text)
    out = fold_arabic(out)
    out = ascii_digits(out).lower()
    out = out.replace("×", "x").replace("–", "-").replace("—", "-")
    out = re.sub(r"\s*-\s*", "-", out)
    out = re.sub(r"[.,;:]+", " ", out)
    out = re.sub(r"\s+", " ", out)
    return out.strip()


_FORM_ALIASES: dict[str, str] = {
    "tab": "Tab", "tabs": "Tab", "tablet": "Tab", "tablets": "Tab", "tbl": "Tab",
    "cap": "Cap", "caps": "Cap", "capsule": "Cap", "capsules": "Cap",
    "syr": "Syr", "syrup": "Syr", "sirup": "Syr",
    "susp": "Susp", "suspension": "Susp",
    "oint": "Oint", "ointment": "Oint", "emulgel": "Oint", "gel": "Oint",
    "creme": "Creme", "cream": "Creme",
    "drops": "Drops", "drop": "Drops", "eye drops": "Drops",
    "inj": "Inj", "injection": "Inj", "amp": "Inj", "vial": "Inj",
    "supp": "Supp", "suppository": "Supp",
    "inh": "Inh", "inhaler": "Inh", "spray": "Inh",
    # عربي
    "اقراص": "Tab", "قرص": "Tab", "تابلت": "Tab",
    "كبسولات": "Cap", "كبسوله": "Cap", "كبسولة": "Cap", "كامبسول": "Cap",
    "شراب": "Syr", "سيرب": "Syr",
    "معلق": "Susp", "سسبنشن": "Susp",
    "مرهم": "Oint", "دهان": "Oint", "جل": "Oint",
    "كريم": "Creme",
    "قطره": "Drops", "قطرة": "Drops",
    "حقن": "Inj", "امبول": "Inj", "امبوله": "Inj",
    "لبوس": "Supp", "تحاميل": "Supp",
    "بخاخ": "Inh", "استنشاق": "Inh",
}


def normalize_form(text: str) -> str:
    """يحوّل أي شكل دوائي مكتوب لأقرب كود من القايمة المقفولة، أو '' لو مش معروف."""
    if not text:
        return ""
    key = field_key(text)
    key = re.sub(r"[^a-z\s\u0600-\u06FF]", "", key).strip()
    if not key:
        return ""
    if key in _FORM_ALIASES:
        return _FORM_ALIASES[key]
    for word in key.split():
        if word in _FORM_ALIASES:
            return _FORM_ALIASES[word]
    return ""


def form_from_raw(raw: str) -> str:
    """زي normalize_form بس بيقبل أكواد القاعدة (Tab, Syr, ...) زي ما هي."""
    code = normalize_form(raw)
    if code:
        return code
    for candidate in FORM_CODES:
        if raw.strip().lower() == candidate.lower():
            return candidate
    return ""


def levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        current = [i]
        for j, cb in enumerate(b, start=1):
            cost = 0 if ca == cb else 1
            current.append(
                min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + cost)
            )
        previous = current
    return previous[-1]


def similarity(a: str, b: str) -> float:
    """نسبة تشابه حروف مطبعة (normalized Levenshtein) من 0 لـ 1."""
    a = name_key(a) or a.lower().strip()
    b = name_key(b) or b.lower().strip()
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    return 1.0 - levenshtein(a, b) / max(len(a), len(b))


def is_prefix_family(a: str, b: str) -> bool:
    """عيلة اسم واحدة: PANADOL و PANADOL ADVANCE."""
    ka, kb = name_key(a), name_key(b)
    if not ka or not kb or ka == kb:
        return False
    short, long_ = (ka, kb) if len(ka) < len(kb) else (kb, ka)
    return long_.startswith(short + " ") and len(short) >= 4
