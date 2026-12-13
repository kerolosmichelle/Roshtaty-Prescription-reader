"""عقد الـ JSON (القسم 5 من المواصفات).

كل provider بيرجع نفس الشكل. أي استجابة مش بتطابق الشكل ده بتتحسب فاشلة.
ممنوع نصحح بالتخمين: مفتاح ناقص = فشل، مفتاح زيادة = يتشال ويتسجل في اللوج.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

BEGIN = "RX_BEGIN"
END = "RX_END"

FIELDS = ("name", "strength", "form", "dose", "frequency", "duration")

# الشكل الدوائي: قايمة مقفولة زي ما المواصفات بتقول
FORM_CODES = (
    "Tab",
    "Cap",
    "Syr",
    "Susp",
    "Oint",
    "Creme",
    "Drops",
    "Inj",
    "Supp",
    "Inh",
)


class ContractError(ValueError):
    """استجابة مش بتطابق العقد."""


@dataclass(frozen=True)
class Medicine:
    name: str = ""
    strength: str = ""
    form: str = ""
    dose: str = ""
    frequency: str = ""
    duration: str = ""

    def as_dict(self) -> dict[str, str]:
        return {f: getattr(self, f) for f in FIELDS}


@dataclass
class Reading:
    medicines: list[Medicine] = field(default_factory=list)
    unclear: list[str] = field(default_factory=list)
    notes: str = ""
    stripped_keys: list[str] = field(default_factory=list)
    raw: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "medicines": [m.as_dict() for m in self.medicines],
            "unclear": list(self.unclear),
            "notes": self.notes,
        }

    @property
    def is_empty(self) -> bool:
        return not self.medicines


_FENCE = re.compile(r"^```[a-zA-Z]*\s*|\s*```$", re.MULTILINE)


def extract_block(raw: str) -> str:
    """ياخد بلوك RX_BEGIN..RX_END ويرمي أي كلام حواليه (markdown أو غيره)."""
    if not raw or not raw.strip():
        raise ContractError("empty response")
    text = _FENCE.sub("", raw)
    start = text.find(BEGIN)
    if start == -1:
        raise ContractError("RX_BEGIN not found")
    stop = text.find(END, start)
    if stop == -1:
        raise ContractError("RX_END not found")
    return text[start + len(BEGIN) : stop].strip()


def _require_str(obj: dict[str, Any], key: str, where: str) -> str:
    if key not in obj:
        raise ContractError(f"{where}: missing key {key!r}")
    value = obj[key]
    if value is None:
        raise ContractError(f"{where}: key {key!r} is null, must be a string")
    if not isinstance(value, str):
        raise ContractError(f"{where}: key {key!r} is not a string")
    return value.strip()


def parse_reading(raw: str) -> Reading:
    """يحوّل نص الـ provider لـ Reading صالح، أو يرفع ContractError."""
    block = extract_block(raw)
    try:
        data = json.loads(block)
    except json.JSONDecodeError as exc:
        raise ContractError(f"invalid JSON: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise ContractError("top level is not an object")

    for key in ("medicines", "unclear", "notes"):
        if key not in data:
            raise ContractError(f"missing top-level key {key!r}")

    raw_medicines = data["medicines"]
    if not isinstance(raw_medicines, list):
        raise ContractError("'medicines' is not a list")

    stripped: list[str] = []
    medicines: list[Medicine] = []
    for index, item in enumerate(raw_medicines):
        where = f"medicines[{index}]"
        if not isinstance(item, dict):
            raise ContractError(f"{where} is not an object")
        extra = sorted(set(item) - set(FIELDS))
        if extra:
            stripped.extend(f"{where}.{k}" for k in extra)
        values = {f: _require_str(item, f, where) for f in FIELDS}
        medicines.append(Medicine(**values))

    unclear_raw = data["unclear"]
    if not isinstance(unclear_raw, list) or any(
        not isinstance(x, str) for x in unclear_raw
    ):
        raise ContractError("'unclear' is not a list of strings")

    notes = data["notes"]
    if not isinstance(notes, str):
        raise ContractError("'notes' is not a string")

    extra_top = sorted(set(data) - {"medicines", "unclear", "notes"})
    if extra_top:
        stripped.extend(extra_top)

    return Reading(
        medicines=medicines,
        unclear=[u.strip() for u in unclear_raw if u.strip()],
        notes=notes.strip(),
        stripped_keys=stripped,
        raw=raw,
    )


def coerce_reading(data: dict[str, Any]) -> Reading:
    """للتصحيحات اللي جاية من المستخدم: نفس الشكل، من غير RX block.

    هنا بس بنسمح بخانة ناقصة تتفسر كنص فاضي، لأن ده تصحيح بني آدم مش رد
    provider: رد الـ provider الناقص بيتحسب فاشل زي ما القسم 5 بيقول.
    """
    medicines_raw = data.get("medicines") or []
    if not isinstance(medicines_raw, list):
        raise ContractError("'medicines' is not a list")
    medicines: list[Medicine] = []
    for index, item in enumerate(medicines_raw):
        if not isinstance(item, dict):
            raise ContractError(f"medicines[{index}] is not an object")
        values = {}
        for field in FIELDS:
            value = item.get(field, "")
            if value is None:
                value = ""
            if not isinstance(value, str):
                raise ContractError(f"medicines[{index}].{field} is not a string")
            values[field] = value.strip()
        medicines.append(Medicine(**values))

    unclear_raw = data.get("unclear") or []
    if not isinstance(unclear_raw, list):
        raise ContractError("'unclear' is not a list of strings")
    notes = data.get("notes") or ""
    if not isinstance(notes, str):
        raise ContractError("'notes' is not a string")
    return Reading(
        medicines=medicines,
        unclear=[str(x).strip() for x in unclear_raw if str(x).strip()],
        notes=notes.strip(),
    )


def dump_contract(reading: Reading) -> str:
    body = json.dumps(reading.as_dict(), ensure_ascii=False)
    return f"{BEGIN}\n{body}\n{END}"
