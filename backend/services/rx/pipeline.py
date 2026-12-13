"""Run the analysis steps in order and shape one API response.

    text -> line filter -> fuzzy match -> interaction check -> options

The steps are separate modules so each can be tested on its own; this file only
puts them in order and trims the result for the browser.
"""

from __future__ import annotations

from . import messages
from .fuzzy_match import get_index
from .interactions import REVIEW_ONLY, get_engine
from .line_filter import classify_lines
from .substitution import get_substitution

MAX_LINES = 80

DISCLAIMER = (
    "Every line that looks like a medicine is matched to the closest product in the "
    "medicine database and marked with how confident that pick is; check the weak and "
    "medium picks against the original prescription. The interaction check reads FDA "
    "label text, is for pharmacist review, and is not a prescribing authority. Nothing "
    "is dispensed, replaced or changed by this system."
)


def _medicine_summary(line_index: int, match: dict) -> dict:
    candidate = match["candidate"] or {}
    return {
        "line_index": line_index,
        "raw_line": match["raw_line"],
        "brand_name": candidate.get("brand_name"),
        "generic_name": candidate.get("generic_name"),
        "dosage_form": candidate.get("dosage_form"),
        "strength": candidate.get("strength"),
        "tier": candidate.get("tier"),
        "product_id": candidate.get("product_id"),
        "has_composition": candidate.get("has_composition"),
        "score": candidate.get("score"),
        "confidence": candidate.get("confidence"),
        "band": candidate.get("band"),
        "matched_on": candidate.get("matched_on"),
        "matched_text": candidate.get("matched_text"),
        "needs_review": match["needs_review"],
        "review_reason": match["review_reason"],
    }


def _localise(result: dict) -> None:
    """Rewrite the sentences this API generates in Arabic, in place.

    The English response never passes through here, so it stays exactly what it
    was. Drug names, strengths and doses are left alone, and the label quote
    stays in English with an Arabic line saying so.
    """
    result["disclaimer"] = messages.DISCLAIMER_AR
    result["review_notice"] = messages.REVIEW_ONLY_AR

    # Every field here is read with .get: a line can be a resolved medicine, an
    # unanswered line or an unchecked one, and no shape is allowed to raise on a
    # missing key and take the whole analysis down with it.
    for finding in result.get("interactions") or []:
        rule = finding.get("rule") or ""
        ingredients = finding.get("ingredients") or []
        finding["title"] = messages.finding_title(rule, ingredients)
        finding["message"] = messages.finding_message(finding)
        severity = finding.get("severity") or "medium"
        finding["severity_label"] = messages.SEVERITY_LABEL_AR.get(severity, severity)

    for medicine in result.get("medicines") or []:
        if medicine.get("status") == "not_in_database":
            medicine["reason"] = messages.empty_answer_reason(medicine)
            continue
        medicine["review_reason"] = messages.review_reason(medicine.get("review_reason"), "ar")

    for item in result.get("unchecked") or []:
        item["reason"] = messages.UNCHECKED_REASON_AR

    for proposal in result.get("substitutions") or []:
        proposal["advisory"] = messages.ADVISORY_AR
        if proposal.get("note"):
            proposal["note"] = messages.substitution_note(
                messages.substitution_note_kind(proposal["note"])
            )


def analyse_text(text: str, patient_name: str | None = None, language: str | None = None) -> dict:
    """Analyse one block of OCR text. Raises ValueError on empty input.

    `language` is the language the caller asked for ("ar", "arabic", "ar-EG", or
    nothing for English). It only decides which language the generated sentences
    are written in; the analysis itself is the same either way.
    """
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Send the OCR text of a prescription.")

    index = get_index()
    labels = classify_lines(text, [patient_name] if patient_name else None)[:MAX_LINES]

    medicines: list[dict] = []
    picked: list[dict] = []
    for position, label in enumerate(labels):
        if label["kind"] != "medicine":
            continue
        match = index.match_line(label["raw"])
        if match["candidate"] is None:
            # A line that names something the database does not hold is still
            # shown, with the reason, instead of disappearing from the list.
            medicines.append(
                {
                    "line_index": position,
                    "raw_line": match["raw_line"],
                    "brand_name": None,
                    "status": match.get("status", "not_in_database"),
                    "unknown_words": match.get("unknown_words", []),
                    "reason": match["review_reason"],
                    "needs_review": True,
                    "band": "low",
                    "confidence": 0.0,
                    "score": 0.0,
                }
            )
            continue
        summary = _medicine_summary(position, match)
        summary["status"] = "resolved"
        medicines.append(summary)
        picked.append({"line_index": position, "raw_line": match["raw_line"],
                       "candidate": match["candidate"]})

    engine = get_engine(index.db_path)
    checked = engine.check(picked)
    proposals = get_substitution(index).suggest(picked, checked["findings"])

    result = {
        "success": True,
        "disclaimer": DISCLAIMER,
        "review_notice": REVIEW_ONLY,
        "lines": [
            {"index": position, "raw": label["raw"], "kind": label["kind"], "reason": label["reason"]}
            for position, label in enumerate(labels)
        ],
        "medicines": medicines,
        "interactions": checked["findings"],
        "substitutions": proposals,
        "unchecked": checked["unchecked"],
        "stats": {
            "lines": len(labels),
            "medicine_lines": len(medicines),
            "needs_review": sum(1 for item in medicines if item["needs_review"]),
            "interactions": len(checked["findings"]),
            "options": sum(len(entry["options"]) for entry in proposals),
            "unchecked": len(checked["unchecked"]),
        },
    }

    if messages.language_code(language) == "ar":
        _localise(result)

    return result
