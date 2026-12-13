"""المقارنة بين إجابات الـ providers (القسم 6 من المواصفات).

المقارنة مش تصويت على «أحسن provider». بتدور على اتفاق: أي حاجة مش متفق عليها
بتروح unclear. ممنوع نختار الإجابة اللي شكلها أرجح، وممنوع نستخدم قاعدة
الأدوية عشان نحسم اسم اختلف عليه providerين.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from app.contract import FIELDS, Medicine, Reading
from app.core.normalize import field_key, is_prefix_family, name_key, similarity

NAME_SIMILARITY_MIN = 0.85

# أسماء الخانات للمستخدم (صندوق unclear بيتكلم عربي، مش أسماء حقول)
FIELD_LABELS = {
    "name": "الاسم",
    "strength": "التركيز",
    "form": "الشكل",
    "dose": "الجرعة",
    "frequency": "عدد المرات",
    "duration": "المدة",
}


@dataclass
class ProviderAnswer:
    """إجابة provider واحد بعد البارس."""

    provider: str
    model: str
    reading: Reading | None = None
    error: str | None = None
    error_kind: str | None = None
    latency_ms: int = 0

    @property
    def ok(self) -> bool:
        return self.reading is not None and self.error is None


@dataclass
class ConsensusRow:
    name: str
    strength: str
    form: str
    dose: str
    frequency: str
    duration: str
    providers: list[str]
    position: float
    fields_agreed: dict[str, bool]
    field_values: dict[str, dict[str, str]]
    confidence: str = "medium"
    note: str | None = None

    def as_dict(self) -> dict:
        data = {
            "name": self.name,
            "strength": self.strength,
            "form": self.form,
            "dose": self.dose,
            "frequency": self.frequency,
            "duration": self.duration,
            "confidence": self.confidence,
            "providers": list(self.providers),
            "fields_agreed": dict(self.fields_agreed),
        }
        if self.note:
            data["note"] = self.note
        return data


@dataclass
class UnclearItem:
    text: str
    reason: str
    readings: dict[str, str] = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {"text": self.text, "reason": self.reason, "readings": dict(self.readings)}


@dataclass
class ConsensusResult:
    medicines: list[ConsensusRow]
    unclear: list[UnclearItem]
    providers_ok: int
    providers_failed: int
    notes: list[str] = field(default_factory=list)


class NoReadings(RuntimeError):
    """مفيش أي قراءة صالحة، يعني كل الـ providers فشلت."""


@dataclass
class _Line:
    provider: str
    index: int
    medicine: Medicine
    key: str


def _lines(answers: Iterable[ProviderAnswer]) -> list[_Line]:
    lines: list[_Line] = []
    for answer in answers:
        if not answer.ok or answer.reading is None:
            continue
        for index, medicine in enumerate(answer.reading.medicines):
            if not medicine.name.strip():
                # سطر من غير اسم: مينفعش يتحط في الجدول ولا يتقارن
                continue
            lines.append(_Line(answer.provider, index, medicine, name_key(medicine.name)))
    return lines


def _belongs(line: _Line, group: list[_Line]) -> bool:
    """سطرين في نفس المجموعة لو التشابه ≥ 0.85 أو واحد بادئة للتاني."""
    for member in group:
        if similarity(line.key, member.key) >= NAME_SIMILARITY_MIN:
            return True
        if is_prefix_family(line.key, member.key):
            return True
    return False


def _group(lines: list[_Line]) -> list[list[_Line]]:
    """تجميع السطور بترتيبها. مجموعة واحدة ما بتاخدش أكتر من سطر من نفس الـ provider."""
    groups: list[list[_Line]] = []
    for line in lines:
        placed = False
        for group in groups:
            if any(member.provider == line.provider for member in group):
                continue
            if _belongs(line, group):
                group.append(line)
                placed = True
                break
        if not placed:
            groups.append([line])
    return groups


def _most_common(values: list[str]) -> str:
    counts: dict[str, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    if not counts:
        return ""
    # أعلى تكرار، وعند التعادل أول قيمة بترتيب الـ providers
    best = max(counts.values())
    for value in values:
        if counts[value] == best:
            return value
    return values[0]


def compare(
    answers: Iterable[ProviderAnswer],
    consensus_min: int = 2,
    prompt_version: str = "",
) -> ConsensusResult:
    answers = list(answers)
    ok = [a for a in answers if a.ok]
    failed = [a for a in answers if not a.ok]
    if not ok:
        raise NoReadings("no provider returned a valid reading")

    notes: list[str] = []
    if prompt_version:
        notes.append(f"prompt_version={prompt_version}")
    if len(ok) == 1:
        notes.append("قراءة واحدة فقط: كل السطور بتروح unclear لحد ما يبقى فيه قراءتين")

    lines = _lines(ok)
    groups = _group(lines)
    medicines: list[ConsensusRow] = []
    unclear: list[UnclearItem] = []

    for group in groups:
        providers = sorted({line.provider for line in group})
        readings_by_provider = {line.provider: line.medicine.name for line in group}
        position = sum(line.index for line in group) / len(group)

        if len(providers) < max(2, consensus_min):
            reason = (
                "قراءة واحدة فقط"
                if len(providers) == 1
                else f"اتفق عليه {len(providers)} من {len(ok)} قراءات"
            )
            unclear.append(
                UnclearItem(text=group[0].medicine.name, reason=reason, readings=readings_by_provider)
            )
            continue

        field_values: dict[str, dict[str, str]] = {}
        agreed: dict[str, bool] = {}
        chosen: dict[str, str] = {}
        # الاسم اتحسم بالتجميع نفسه، فمش بيدخل مقارنة الخانات
        agreed["name"] = True
        for name in [f for f in FIELDS if f != "name"]:
            values = {line.provider: getattr(line.medicine, name) for line in group}
            field_values[name] = values
            keys = {field_key(v) for v in values.values()}
            is_agreed = len(keys) == 1
            agreed[name] = is_agreed
            if is_agreed:
                chosen[name] = _most_common(list(values.values()))
            else:
                chosen[name] = ""
                unclear.append(
                    UnclearItem(
                        text=f"{group[0].medicine.name}: {FIELD_LABELS.get(name, name)}",
                        reason="القراءات مختلفة على الخانة دي",
                        readings={p: v for p, v in values.items()},
                    )
                )

        # الاسم: لو المفاتيح مختلفة (عيلة اسم) بنعرض أكتر صيغة مكتوبة
        display_name = _most_common([line.medicine.name for line in group])
        row = ConsensusRow(
            name=display_name,
            strength=chosen.get("strength", ""),
            form=chosen.get("form", ""),
            dose=chosen.get("dose", ""),
            frequency=chosen.get("frequency", ""),
            duration=chosen.get("duration", ""),
            providers=providers,
            position=position,
            fields_agreed=agreed,
            field_values=field_values,
        )
        medicines.append(row)

    # سطور الـ providers اللي مش مقروءة أصلًا بتتضاف لصندوق unclear زي ما هي
    seen_unclear: set[str] = set()
    for answer in ok:
        for text in answer.reading.unclear:  # type: ignore[union-attr]
            key = field_key(text)
            if key in seen_unclear:
                continue
            seen_unclear.add(key)
            unclear.append(
                UnclearItem(text=text, reason="مش مقروء بثقة في قراءة واحدة على الأقل")
            )

    medicines.sort(key=lambda row: row.position)
    return ConsensusResult(
        medicines=medicines,
        unclear=unclear,
        providers_ok=len(ok),
        providers_failed=len(failed),
        notes=notes,
    )


def confidence_for(row: ConsensusRow, match_kind: str | None, providers_total: int) -> str:
    """الثقة (القسم 6): عدد المتفقين + هل الاسم طابق القاعدة بالظبط ولا fuzzy.

    high   = 3 متفقة + الاسم exact في القاعدة + كل الخانات المكتوبة متفقة
    medium = 2 متفقة، أو 3 متفقة والاسم fuzzy أو مش موجود في القاعدة
    low    = مفيش اتفاق على الاسم، أو خانة أساسية (الاسم أو التركيز) مختلفة
    """
    agreed_name = row.fields_agreed.get("name", True)
    agreed_strength = row.fields_agreed.get("strength", True)
    if not agreed_name or not agreed_strength:
        return "low"
    written_fields = [
        f for f in FIELDS if any(v.strip() for v in row.field_values.get(f, {}).values())
    ]
    all_written_agreed = all(row.fields_agreed.get(f, True) for f in written_fields)
    if len(row.providers) >= 3 and match_kind == "exact" and all_written_agreed:
        return "high"
    if len(row.providers) >= 2:
        return "medium"
    return "low"
