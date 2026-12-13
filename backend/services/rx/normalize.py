"""Text normalisation shared by the Roshaty analysis modules.

Pure text handling: no database, no OCR, no parser. Everything works on one
OCR line at a time, because a prescription is read line by line.
"""

from __future__ import annotations

import re

# Arabic letters are folded so OCR output and database spellings meet.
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

# Arabic-Indic digits (an Egyptian keyboard, and many Arabic OCR runs) and the
# extended Persian forms, with the Arabic decimal and thousands marks.
_DIGITS = str.maketrans(
    {
        **{chr(0x0660 + index): str(index) for index in range(10)},
        **{chr(0x06F0 + index): str(index) for index in range(10)},
        0x066B: ".",
        0x066C: "",
    }
)

# Bidi marks Tesseract leaves in Arabic output: invisible, and they break every
# regex and every exact comparison downstream.
_BIDI = re.compile(r"[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]")

# The Arabic article is written onto the word it marks. Dropping it on both the
# line and the database name keeps the two comparable ("القرص" -> "قرص").
_AR_ARTICLE = re.compile(r"(?<![^\s])\u0627\u0644(?=[\u0621-\u064a]{3,})")


def fold_digits(text: str) -> str:
    """Latin digits and no bidi marks, whatever script the digits came in."""
    if not text:
        return ""
    return _BIDI.sub("", text).translate(_DIGITS)

# Digits OCR swaps for letters inside a name ("Z1THRO", "8ETADERM").
_LEET = str.maketrans(
    {"0": "O", "1": "I", "2": "Z", "3": "E", "4": "A", "5": "S", "6": "G", "7": "T", "8": "B", "9": "G"}
)

# Dosage forms, keyed by the token that shows up on a prescription line.
FORM_WORDS = {
    "TAB": "tablet", "TABS": "tablet", "TABLET": "tablet", "TABLETS": "tablet",
    "TBL": "tablet", "TBS": "tablet",
    "CAP": "capsule", "CAPS": "capsule", "CAPSULE": "capsule", "CAPSULES": "capsule",
    "SYR": "syrup", "SYRUP": "syrup", "SYP": "syrup",
    "SUSP": "suspension", "SUSPENSION": "suspension",
    "SACHET": "sachet", "SACHETS": "sachet", "SACH": "sachet",
    "CREAM": "cream", "CRM": "cream",
    "OINT": "ointment", "OINTMENT": "ointment",
    "GEL": "gel", "LOTION": "lotion", "LOT": "lotion",
    "VIAL": "vial", "AMP": "ampoule", "AMPOULE": "ampoule",
    "INJ": "injection", "INJECTION": "injection",
    "INHALER": "inhaler", "SPRAY": "spray",
    "SUPP": "suppository", "SUPPOSITORY": "suppository", "SUPPOSITORIES": "suppository",
    "DROPS": "drops", "DROP": "drops",
    "SOLUTION": "solution", "SOL": "solution",
    "PATCH": "patch", "PATCHES": "patch",
}

# Arabic dosage forms, written the way fold() leaves them (ة -> ه, أ -> ا).
_ARABIC_FORMS = {
    "tablet": "قرص اقراص حب حبوب حبه",
    "capsule": "كبسوله كبسولات كبسول",
    "syrup": "شراب شربات سيرب",
    "drops": "نقط قطره قطرات",
    "suppository": "لبوس لبوسه تحاميل تحميله",
    "ointment": "مرهم مراهم",
    "cream": "كريم كريمات",
    "gel": "جل جيل",
    "lotion": "لوشن غسول",
    "injection": "امبول امبوله امبولات فيال فياله حقنه ابره انجكشن",
    "spray": "بخاخ بخاخه سبراي",
    "inhaler": "استنشاق",
    "sachet": "اكياس كيس ساشيه",
    "solution": "محلول",
    "suspension": "معلق",
    "patch": "لاصقه لصقه",
}
for _family, _words in _ARABIC_FORMS.items():
    for _word in _words.split():
        FORM_WORDS[_word] = _family

# Form codes in the database that mean the same thing to a reader.
FORM_FAMILIES = {
    "tablet": "tablet", "capsule": "capsule", "syrup": "syrup", "suspension": "suspension",
    "sachet": "sachet", "cream": "cream", "ointment": "ointment", "gel": "gel",
    "lotion": "lotion", "vial": "injection", "ampoule": "injection", "injection": "injection",
    "inhaler": "inhaler", "spray": "spray", "suppository": "suppository",
    "oral_drops": "drops", "eye_drops": "drops", "ear_drops": "drops", "drops": "drops",
    "nasal_drops": "drops", "nasal_spray": "spray",
    "solution": "solution", "patch": "patch",
}

# Words that carry no name: doses, counts, prescription shorthand.
NOISE_TOKENS = {
    "MG", "MCG", "GM", "G", "KG", "ML", "IU", "I", "U", "UNIT", "UNITS", "MEQ", "%",
    "RX", "SIG", "DISP", "QTY", "NO", "TAB", "TABS", "CAP", "CAPS", "X", "TIMES",
    "TABLET", "TABLETS", "CAPSULE", "CAPSULES", "DAILY", "DAY", "DAYS", "WEEK", "WEEKS",
    "MONTH", "MONTHS", "MORNING", "EVENING", "NIGHT", "NIGHTLY", "MEAL", "MEALS",
    "FOOD", "AFTER", "BEFORE", "WITH", "EVERY", "HOUR", "HOURS", "TAKE", "USE",
    "APPLY", "NEEDED", "ONCE", "TWICE", "THRICE", "THREE", "FOUR", "FIVE", "SIX",
    "OD", "BD", "BID", "TDS", "TID", "QID", "QDS", "QHS", "PRN", "SOS", "STAT",
    "FOR", "AND", "OF", "IN", "ON", "TO", "PER", "EACH", "UNTIL", "TILL", "PLUS",
    "ALSO", "THEN", "OR", "AT", "BY", "IS", "IF", "NO", "ANY", "ALL", "ONE", "TWO",
    "DATE", "DATED", "TIME", "TOTAL", "MG/5ML",
}

# Arabic words that carry no medicine name: strengths, dose words, timings,
# instructions and letterhead words, as fold() leaves them.
_ARABIC_NOISE = (
    "مجم ملجم ميكروجرام ميكروغرام جم جرام غرام مل مللي وحده وحدات "
    "ملعقه ملاعق صغيره كبيره نصف ربع "
    "مره مرتين مرات كل ساعه ساعات ساعتين "
    "يوم ايام يومين يوميا اسبوع اسابيع اسبوعين شهر شهور اشهر لمده مده "
    "صباحا مساء ليلا ظهرا عصرا قبل بعد الاكل اكل الطعام طعام الوجبات وجبه وجبات "
    "مع علي الريق ريق معده فارغه عند الحاجه حاجه حسب "
    "دهان موضعي موضعيا فمويا "
    "واحد واحده اثنين اتنيين ثلاث ثلاثه اربع اربعه خمس خمسه ست سته سبع سبعه "
    "ثمان ثمانيه تسع تسعه عشر عشره "
    "روشته روشته المريض مريض الاسم اسم السن العمر النوع الجنس الوزن العنوان "
    "التاريخ التشخيص دكتور د عياده مستشفي مركز صيدليه معمل تحاليل هاتف تليفون موبايل"
)
NOISE_TOKENS |= set(_ARABIC_NOISE.split())

_DOSE_RE = re.compile(r"^\d+(?:[.,]\d+)?(?:MG|MCG|GM|G|ML|IU|MEQ|%|UNITS?)?$")
_DOSE_SPLIT_RE = re.compile(r"^(\d+(?:[.,]\d+)?)(MG|MCG|GM|G|ML|IU|MEQ|%|UNITS?)?$")
_FREQ_RE = re.compile(r"^(?:[0-4]X[0-9]|[X][0-9]|[0-9]X[A-Z]?|[0-9]{1,2}/[0-9]{1,2})$")
_STRENGTH_RE = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*"
    r"(MG|MCG|GM|G|ML|IU|MEQ|%|UNITS?|"
    r"ميكروجرام|ميكروغرام|ملجم|مجم|جرام|غرام|جم|وحدات|وحده|مل)"
    r"(?![A-Z0-9\u0600-\u06ff])",
    re.IGNORECASE,
)

# Arabic strength units, reduced to the unit the English path writes.
_ARABIC_UNITS = {
    "مجم": "MG",
    "ملجم": "MG",
    "ميكروجرام": "MCG",
    "ميكروغرام": "MCG",
    "جم": "G",
    "جرام": "G",
    "غرام": "G",
    "مل": "ML",
    "وحده": "UNITS",
    "وحدات": "UNITS",
}


def fold(text: str) -> str:
    """Upper-case, fold Arabic variants, strip diacritics, punctuation to space."""
    if not text:
        return ""
    out = fold_digits(text).strip().upper().translate(_AR_FOLD)
    out = _AR_MARKS.sub("", out)
    out = _NON_WORD.sub(" ", out)
    out = _AR_ARTICLE.sub("", out)
    return re.sub(r"\s+", " ", out).strip()


def tokens(text: str) -> list[str]:
    """Folded whitespace tokens of a line."""
    folded = fold(text)
    return folded.split() if folded else []


def compact(text: str) -> str:
    """Folded text with every space removed, for word-merge comparisons."""
    return re.sub(r"\s+", "", fold(text))


def is_dose(token: str) -> bool:
    """True for a bare number, a strength, or a dose count such as '1X2'."""
    if not token:
        return True
    return bool(_DOSE_RE.match(token) or _FREQ_RE.match(token))


def is_form(token: str) -> bool:
    return token in FORM_WORDS


def form_family(code: str | None) -> str | None:
    if not code:
        return None
    return FORM_FAMILIES.get(code, code)


def deleet(token: str) -> str:
    """Turn digit-for-letter OCR slips back into letters, when that is plausible."""
    if len(token) < 4:
        return token
    digits = sum(ch.isdigit() for ch in token)
    letters = sum(ch.isalpha() for ch in token)
    if not digits or letters < 3 or digits > 3:
        return token
    if _DOSE_RE.match(token) or _FREQ_RE.match(token):
        return token
    return token.translate(_LEET)


def name_tokens(line: str) -> list[str]:
    """The tokens of a line that could belong to a medicine name.

    Doses, strengths, dose counts, dosage forms and prescription shorthand are
    dropped; single letters and bare numbers are treated as OCR debris.
    """
    out: list[str] = []
    for token in tokens(line):
        if token in NOISE_TOKENS or is_dose(token) or is_form(token):
            continue
        token = deleet(token)
        if len(token) < 2 or sum(ch.isalpha() for ch in token) < 2:
            continue
        out.append(token)
    return out


def strengths(line: str) -> set[str]:
    """Strength strings named on a line, normalised ('500 mg' -> '500MG')."""
    found: set[str] = set()
    for number, unit in _STRENGTH_RE.findall(fold_digits(line or "")):
        unit = _ARABIC_UNITS.get(unit, unit.upper())
        found.add(f"{number.replace(',', '.')}{unit}")
    return found


def strength_components(values) -> set[str]:
    """The parts of a strength, so 125MG matches 125MG/5ML.

    A syrup is written 125MG/5ML and a prescription line often carries only the
    125MG. Comparing whole strings says those disagree, which is wrong: the
    first number and unit is the amount of drug, the rest is the volume it is
    dissolved in.
    """
    out: set[str] = set()
    for value in values or ():
        for part in re.split(r"[/+\\]", value or ""):
            part = part.strip().upper()
            if part:
                out.add(part)
    return out


def forms(line: str) -> set[str]:
    """Dosage-form families named on a line ('tab' -> 'tablet')."""
    return {FORM_WORDS[token] for token in tokens(line) if token in FORM_WORDS}
