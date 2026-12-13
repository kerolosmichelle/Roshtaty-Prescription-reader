"""The sentences the API generates, in the language the request asks for.

English is the default and is built where it has always been built, so an
English response is byte for byte what it was. Arabic is rendered here from the
same structured facts for a request that asks for Arabic.

Two things are never translated: drug names, strengths and doses, and the FDA
label quote, which stays in English verbatim because translating a regulatory
quote would be inventing text. An Arabic line above the quote says it is quoted
from the label in English.
"""

from __future__ import annotations

import re

ARABIC_WORDS = {"ar", "arabic", "عربي", "عربية"}

DISCLAIMER_AR = (
    "كل سطر يشبه دواءً بيتم مطابقته بأقرب منتج في قاعدة البيانات، ومعاه درجة ثقة؛ "
    "راجع الاختيارات الضعيفة والمتوسطة على الروشتة الأصلية. فحص التفاعلات مبني على "
    "نص النشرة الأمريكية (FDA)، وهو للمراجعة الصيدلية وليس جهة وصف. النظام لا يصرف "
    "ولا يبدّل ولا يغيّر أي دواء."
)

REVIEW_ONLY_AR = (
    "النص ده من نشرة الدواء للمراجعة فقط، وليس جهة وصف. الصيدلي يراجع الروشتة "
    "الأصلية والمريض قبل أي تغيير."
)

ADVISORY_AR = (
    "اقتراح لمراجعة الصيدلي، وليس بديلًا تلقائيًا. الأدوية دي مختلفة في نفس المجموعة، "
    "فتحتاج موافقة الطبيب، والنظام لا يغيّر أي شيء في الروشتة."
)

QUOTE_NOTE_AR = "الاقتباس اللي تحت من نشرة الدواء بالإنجليزية زي ما هو."

NO_ALTERNATIVE_AR = {
    "two_antibiotics": (
        "مفيش بديل مقترح لحالتين مضاد حيوي: أي مضاد تاني بيخلّي نفس المشكلة، "
        "واختيار المضاد المناسب بيعتمد على نوع العدوى، وده مش موجود في قاعدة "
        "البيانات. الصيدلي أو الطبيب هو اللي يحدد مين يفضل."
    ),
    "no_composition": (
        "قاعدة البيانات ملهاش قائمة مكونات للدواء ده، فمفيش بديل ممكن يتفحص مع باقي "
        "الروشتة."
    ),
    "default": (
        "مفيش منتج في نفس المجموعة عدّى باقي أدوية الروشتة، فمفيش بديل مقترح."
    ),
}

SEVERITY_LABEL_AR = {"high": "خطير", "medium": "متوسط", "low": "منخفض"}

EMPTY_ANSWER_AR = "مش موجود في قاعدة البيانات: مفيش منتج أو مادة فعالة بالاسم ده."
NO_NAME_TEXT_AR = "السطر ملهوش نص يشبه اسم دواء."
NO_CLOSE_NAME_AR = "مفيش اسم دواء في قاعدة البيانات قريب من السطر ده."

UNCHECKED_REASON_AR = (
    "قاعدة البيانات ملهاش قائمة مكونات للدواء ده، فمفيش فحص تفاعلات ممكن."
)

# Review reasons are built in the matcher as English sentences. The Arabic text
# is keyed by the same sentence, and anything unrecognised is left as it is
# rather than guessed at.
REVIEW_REASON_AR = {
    "weak text similarity to this product": "تشابه ضعيف في النص مع المنتج ده",
    "moderate text similarity, confirm the name": "تشابه متوسط في النص، أكد الاسم",
    "the strength on the line does not match this product": "التركيز المكتوب لا يطابق المنتج ده",
    "the dosage form on the line does not match this product": "الشكل الدوائي المكتوب لا يطابق المنتج ده",
    "the line has no name-like text": "السطر ملهوش نص يشبه اسم دواء",
    "no medicine name in the database is close to this line": "مفيش اسم دواء في قاعدة البيانات قريب من السطر ده",
}

_ALMOST_AS_CLOSE = re.compile(r"^(?P<name>.+) is almost as close$")


def language_code(value: str | None) -> str:
    """'ar', 'arabic', 'ar-EG', 'عربي' -> 'ar'; anything else -> 'en'."""
    text = (value or "").strip().lower()
    if not text:
        return "en"
    first = re.split(r"[,;]", text)[0].strip()
    if first in ARABIC_WORDS or first.startswith("ar"):
        return "ar"
    return "en"


def review_reason(text: str | None, language: str) -> str:
    """The matcher's English reason, in Arabic when that was asked for."""
    if not text or language != "ar":
        return text or ""
    parts = []
    for part in text.split(";"):
        part = part.strip()
        if not part:
            continue
        translated = REVIEW_REASON_AR.get(part)
        if translated is None:
            match = _ALMOST_AS_CLOSE.match(part)
            translated = f"{match.group('name')} قريب جدًا كمان" if match else part
        parts.append(translated)
    return "؛ ".join(parts)


def empty_answer_reason(medicine: dict) -> str:
    """Arabic text for a line the database could not answer."""
    reason = (medicine.get("reason") or medicine.get("review_reason") or "").lower()
    if "no name-like text" in reason:
        return NO_NAME_TEXT_AR
    if "no medicine name" in reason:
        return NO_CLOSE_NAME_AR
    words = medicine.get("unknown_words") or []
    if words:
        return EMPTY_ANSWER_AR + " (" + ", ".join(words[:3]) + ")"
    return EMPTY_ANSWER_AR


def finding_title(rule: str, ingredients: list[str]) -> str:
    """Arabic title for one finding. Ingredient names stay as they are."""
    if rule == "label_avoid":
        return f"تعارض موثق في نشرة الدواء: {ingredients[0]} مع {ingredients[1]}"
    if rule == "label_caution":
        return f"تفاعل دوائي موثق في النشرة: {ingredients[0]} مع {ingredients[1]}"
    if rule == "same_ingredient":
        return f"نفس المادة الفعالة مكررة في الروشتة: {ingredients[0]}"
    if rule == "two_antibiotics":
        return "مضادان حيويان في نفس الروشتة"
    return "ملاحظة من فحص الأدوية"


def finding_message(finding: dict) -> str:
    """Arabic message for one finding, with the English label quote noted."""
    rule = finding.get("rule")
    ingredients = finding.get("ingredients") or []
    evidence = finding.get("evidence") or {}

    if rule in ("label_avoid", "label_caution"):
        first = ingredients[0] if ingredients else ""
        second = ingredients[1] if len(ingredients) > 1 else ""
        section = "تحت التحذيرات" if rule == "label_avoid" else "تحت التفاعلات الدوائية"
        message = (
            f"نشرة الدواء الأمريكية (FDA) بتذكر {first} مع {second} {section}. "
            "الاتنين موجودين في الروشتة، فراجع الزوج قبل الصرف."
        )
        if evidence.get("context_flag"):
            message += " ملاحظة النشرة أضيق من تحذير مطلق، فالموضوع للمراجعة."
    elif rule == "same_ingredient":
        name = ingredients[0] if ingredients else ""
        message = (
            f"المنتجات دي فيها نفس المادة الفعالة ({name}). ده تنبيه تكرار علاج من "
            "تركيبة الدواء في قاعدة البيانات، وليس حكمًا على الروشتة."
        )
    elif rule == "two_antibiotics":
        names = ", ".join(
            medicine.get("brand_name") or "" for medicine in finding.get("medicines") or []
        ).strip(", ")
        message = (
            f"قاعدة البيانات بتصنّف {names} كمضادات حيوية جهازية. وجود مضادين مع بعض "
            "بيحتاج مراجعة الصيدلي قبل الصرف، وده تنبيه من تصنيف الدواء مش حكم على الحالة."
        )
    else:
        message = "راجع السطر ده على الروشتة الأصلية."

    if evidence.get("label_quote"):
        message += " " + QUOTE_NOTE_AR
    return message


def substitution_note(kind: str) -> str:
    return NO_ALTERNATIVE_AR.get(kind, NO_ALTERNATIVE_AR["default"])


def substitution_note_kind(note: str | None) -> str:
    """Which known note this English sentence is, so it can be re-rendered."""
    from .substitution import NO_ALTERNATIVE

    for kind, text in NO_ALTERNATIVE.items():
        if note and note == text:
            return kind
    return "default"
