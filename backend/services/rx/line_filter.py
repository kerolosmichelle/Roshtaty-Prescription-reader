"""Decide what each OCR line of a prescription is.

A prescription photo contains the patient's name, age and date, the doctor's
letterhead, dosing instructions and a few medicine lines. Only the medicine
lines may be matched to a drug, so this module labels every line first and the
matcher is never pointed at patient data.

The labels are:

    empty        nothing on the line
    noise        no letters at all (rules, phone numbers, stray marks)
    patient      patient name, age, sex, weight, address, phone, file number
    date         a date on its own
    doctor       doctor, clinic, hospital or letterhead
    rx_marker    a bare "Rx" / "R/" that starts the medicine block
    instruction  dosing words only: "1 tab after meals", "1 x 3 for 5 days"
    medicine     a line that names a medicine
"""

from __future__ import annotations

import re

from . import normalize

_LETTERS = re.compile(r"[A-Za-z\u0600-\u06FF]")

PATIENT_LABEL_RE = re.compile(
    r"^\s*(?:patient(?:\s*name)?|pt|name|full\s*name|age|sex|gender|dob|"
    r"date\s*of\s*birth|birth\s*date|weight|height|address|phone|mobile|tel|"
    r"telephone|mrn|file\s*(?:no|number)|id\s*(?:no|number)|national\s*id|"
    r"diagnosis|complaint|"
    # Arabic: "اسم المريض", "السن", "العمر", "النوع", "التاريخ", "التشخيص" ...
    r"اسم\s*المريض|المريض|الاسم|السن|العمر|النوع|الجنس|الوزن|الطول|العنوان|"
    r"التاريخ|التشخيص|تليفون|موبايل|هاتف)\b\s*[:.\-]?",
    re.IGNORECASE,
)

DATE_RE = re.compile(
    r"(\d{1,2}\s*[/\-.]\s*\d{1,2}\s*[/\-.]\s*\d{2,4}|"
    r"\d{4}\s*[/\-.]\s*\d{1,2}\s*[/\-.]\s*\d{1,2}|"
    r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{1,2},?\s+\d{2,4}|"
    r"\d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{2,4})",
    re.IGNORECASE,
)

DOCTOR_RE = re.compile(
    r"\b(dr|doctor|prof|professor|consultant|specialist|clinic|hospital|"
    r"medical\s+cent(?:er|re)|polyclinic|pharmacy|dispensary|laborator(?:y|ies)|"
    r"license|licence|registration|street|st\.|road|rd\.|building|floor|suite|"
    r"fax|e-?mail|www\.|https?|"
    # Arabic letterhead: "دكتور", "عيادة", "مستشفى", "مركز", "صيدلية", "معمل".
    r"دكتور|دكتورة|د\.|عياد[هة]|مستشف[ىي]|مركز|صيدلي[هة]|معمل|تحاليل|"
    r"شارع|توقيع)\b",
    re.IGNORECASE,
)

DATE_LABEL_RE = re.compile(r"^\s*(?:date|dated|d\.?o\.?b)\b\s*[:.\-]?", re.IGNORECASE)

LETTERHEAD_STRONG_RE = re.compile(
    r"\b(dr|doctor|professor|consultant|specialist|clinic|hospital|polyclinic|"
    r"pharmacy|dispensary|laborator(?:y|ies)|medical\s+cent(?:er|re)|"
    r"street|st\.|road|rd\.|avenue|ave\.|building|floor|suite|tel|telephone|"
    r"phone|mobile|fax|address|"
    r"دكتور|دكتورة|عياد[هة]|مستشف[ىي]|صيدلي[هة]|معمل|تحاليل)\b",
    re.IGNORECASE,
)

# A letterhead often names the department rather than the doctor: "Internal
# Medicine", "Family Medicine", "Pediatric Clinic". Those are not medicines, and
# left alone they match EDICIN and Fam in the drug list.
LETTERHEAD_SPECIALTY_RE = re.compile(
    r"\b(?:internal|family|general|community|emergency|critical|intensive|"
    r"child|children|women|men|"
    r"pediatric|paediatric|geriatric|cardio\w*|dermato\w*|ortho\w*|neuro\w*|"
    r"psych\w*|obstetric\w*|gynec\w*|gynaec\w*|gastro\w*|endo\w*|nephro\w*|"
    r"ophthalm\w*|surg\w*|dental|dentistry|physio\w*|nutrition\w*|radiol\w*|"
    r"pathol\w*|an?esth\w*|urol\w*|rheum\w*|pulmon\w*|oncol\w*|hemat\w*|"
    r"hepat\w*|diabet\w*|tropical)\s+"
    r"(?:medicine|med|surgery|care|health|clinic|center|centre|department|dept|unit|"
    r"practice|hospital)\b",
    re.IGNORECASE,
)

DEPARTMENT_RE = re.compile(
    r"\b(department|dept|division|practice|specialist|consultant|consultation)\b",
    re.IGNORECASE,
)

RX_MARKER_RE = re.compile(
    r"^\s*(?:rx|r\s*/|prescription|روشت[هة]|الروشت[هة]|ر)\s*[:.\-]?\s*$",
    re.IGNORECASE,
)

INSTRUCTION_START_RE = re.compile(
    r"^\s*(?:take|use|apply|give|administer|continue|stop|follow|advice|advise|"
    r"drink|keep|avoid|return|increase|reduce|complete|finish|contact|call|visit|"
    r"plenty|rest|hydrate|"
    r"notes?|review|investigations?|refer|come\s+back|"
    r"خذ|تناول|استعمل|استخدم|دهان|استمر|ايقاف|تعليمات|ملاحظات|نصائح)\b",
    re.IGNORECASE,
)

# Arabic page furniture: the hospital or clinic name, the department, the
# doctor's title, the address and the phone. A line with one of these words and
# no dose on it is never a medicine; on an Arabic page it is the whole header.
ARABIC_FURNITURE_RE = re.compile(
    r"مستشف[ىي]|مستوصف|عياد[هة]|مركز|صيدلي[هة]|معمل|مختبر|تحاليل|"
    r"قسم|وحده|إدارة|اداره|هيئ[هة]|نقاب[هة]|وزار[هة]|تأمين|تامين|شركه|شركة|"
    r"دكتور|دكتورة|أ\.?د|ا\.?د|طبيب|الطبيب|استاذ|أستاذ|"
    r"شارع|ش\.|طريق|ميدان|برج|عمار[هة]|الدور|الطابق|"
    r"تليفون|تليفونات|هاتف|موبايل|جوال|فاكس|بريد|"
    r"القاهره|القاهرة|الجيزه|الجيزة|الاسكندري[هة]|الإسكندري[هة]"
)

# A line before the Rx marker that carries no dose at all is the page header,
# whatever words it uses. This is the fallback for a name the OCR garbled, such
# as "د. نورهان عادل" read as "ل نورهان عادل".
# Lines that close a page: "This prescription is valid for 30 days from the
# date of issue.", "Doctor's Signature". They carry a duration, so the dose
# checks do not catch them, and they are never a medicine.
FOOTER_RE = re.compile(
    r"\b(this prescription|prescription is valid|valid for \d+|date of issue|"
    r"doctor'?s signature|signature|stamp|refill|pharmacist)\b",
    re.IGNORECASE,
)

MIN_NAME_LETTERS = 2


def _letters(text: str) -> int:
    return len(_LETTERS.findall(text or ""))


def _patient_name_tokens(line: str) -> set[str]:
    """The part of a patient line that looks like the person's name."""
    stripped = PATIENT_LABEL_RE.sub(" ", line or "", count=1)
    stripped = DATE_RE.sub(" ", stripped)
    stripped = re.sub(r"\b\d+\b", " ", stripped)
    return {
        token
        for token in normalize.tokens(stripped)
        if len(token) >= 3 and token not in normalize.NOISE_TOKENS
    }


def extract_patient_hints(lines: list[str]) -> list[str]:
    """Names taken from labelled patient lines, used to protect bare name lines."""
    hints: list[str] = []
    for line in lines:
        if not PATIENT_LABEL_RE.match(line or ""):
            continue
        tokens = _patient_name_tokens(line)
        if len(tokens) >= 2:
            hints.append(" ".join(sorted(tokens)))
    return hints


def _is_patient_name_line(line: str, hints: list[set[str]]) -> bool:
    """A line made only of the patient's own name tokens."""
    if not hints:
        return False
    tokens = {token for token in normalize.tokens(line) if len(token) >= 3}
    if not tokens:
        return False
    for hint in hints:
        if tokens <= hint:
            return True
    return False


def classify_line(line: str, patient_hints: list[set[str]] | None = None) -> dict:
    """Label one line. Never raises, always returns a kind."""
    raw = line if isinstance(line, str) else ""
    text = raw.strip()
    hints = patient_hints or []

    if not text:
        return {"raw": raw, "kind": "empty", "reason": "blank line"}

    date = DATE_RE.search(text)
    if date and _letters(DATE_RE.sub(" ", text)) < 3:
        return {"raw": raw, "kind": "date", "reason": "a date on its own"}

    if DATE_LABEL_RE.match(text):
        return {"raw": raw, "kind": "date", "reason": "a labelled date field"}

    if _letters(text) == 0:
        return {"raw": raw, "kind": "noise", "reason": "no letters on the line"}

    if PATIENT_LABEL_RE.match(text):
        return {"raw": raw, "kind": "patient", "reason": "labelled patient field"}

    if _is_patient_name_line(text, hints):
        return {"raw": raw, "kind": "patient", "reason": "matches the patient name"}

    if LETTERHEAD_STRONG_RE.search(text) and not (
        normalize.strengths(text) or normalize.forms(text)
    ):
        return {"raw": raw, "kind": "doctor", "reason": "letterhead or doctor line"}

    if LETTERHEAD_SPECIALTY_RE.search(text) and not (
        normalize.strengths(text) or normalize.forms(text)
    ):
        return {"raw": raw, "kind": "doctor", "reason": "a department letterhead"}

    if DEPARTMENT_RE.search(text) and not (normalize.strengths(text) or normalize.forms(text)):
        return {"raw": raw, "kind": "doctor", "reason": "letterhead or doctor line"}

    if FOOTER_RE.search(text) and not (normalize.strengths(text) or normalize.forms(text)):
        return {"raw": raw, "kind": "doctor", "reason": "a footer line"}

    if RX_MARKER_RE.match(text):
        return {"raw": raw, "kind": "rx_marker", "reason": "the Rx block marker"}

    if ARABIC_FURNITURE_RE.search(text) and not (
        normalize.strengths(text) or normalize.forms(text)
    ):
        return {"raw": raw, "kind": "doctor", "reason": "Arabic letterhead or clinic furniture"}

    if DOCTOR_RE.search(text) and not normalize.name_tokens(text):
        return {"raw": raw, "kind": "doctor", "reason": "letterhead or doctor line"}

    if DOCTOR_RE.match(text):
        return {"raw": raw, "kind": "doctor", "reason": "letterhead or doctor line"}

    name_tokens = normalize.name_tokens(text)
    if not name_tokens:
        return {"raw": raw, "kind": "instruction", "reason": "dosing words only"}

    if INSTRUCTION_START_RE.match(text) and (
        len(name_tokens) < MIN_NAME_LETTERS
        or not (normalize.strengths(text) or normalize.forms(text))
    ):
        # "Drink plenty of water. Return if the fever persists." starts with an
        # instruction and names no strength or dosage form: it is advice, not a
        # product, however many words it has.
        return {"raw": raw, "kind": "instruction", "reason": "advice, not a medicine"}

    return {"raw": raw, "kind": "medicine", "reason": "a name plus a dose or form"}


def classify_lines(text: str, patient_names: list[str] | None = None) -> list[dict]:
    """Label every line of an OCR block, in order."""
    lines = (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    hints: list[set[str]] = []
    for name in extract_patient_hints(lines) + list(patient_names or []):
        tokens = {token for token in normalize.tokens(name) if len(token) >= 3}
        if tokens:
            hints.append(tokens)
    labelled = [classify_line(line, hints) for line in lines]

    # On a page with an Rx marker, everything above it that carries no dose is
    # furniture: the hospital, the department, the doctor, the address. The
    # marker is what tells the two blocks apart when the words do not.
    marker = next(
        (index for index, item in enumerate(labelled) if item["kind"] == "rx_marker"),
        None,
    )
    if marker:
        for item in labelled[:marker]:
            if item["kind"] != "medicine":
                continue
            if normalize.strengths(item["raw"]) or normalize.forms(item["raw"]):
                continue
            item["kind"] = "doctor"
            item["reason"] = "page furniture above the Rx block"
    return labelled


def medicine_lines(text: str, patient_names: list[str] | None = None) -> list[dict]:
    """Only the lines that may be matched to a medicine."""
    return [item for item in classify_lines(text, patient_names) if item["kind"] == "medicine"]
