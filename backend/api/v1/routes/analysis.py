"""Prescription analysis endpoint: matching, line filter, conflicts, options."""

import sqlite3

from flask import Blueprint, jsonify, request

from services.rx.pipeline import analyse_text

analysis_bp = Blueprint("analysis", __name__, url_prefix="/api/v1/analysis")

MAX_TEXT = 20000


@analysis_bp.route("/prescription", methods=["POST"])
def analyse_prescription():
    payload = request.get_json(silent=True) or {}
    text = payload.get("text") if isinstance(payload, dict) else None
    patient_name = payload.get("patient_name") if isinstance(payload, dict) else None
    # The language the panel asks for. The frontend already sends it; the header
    # is accepted too so a plain HTTP client can ask the same way.
    language = None
    if isinstance(payload, dict):
        language = payload.get("language") or payload.get("lang")
    if not language:
        language = request.headers.get("Accept-Language")

    if not isinstance(text, str) or not text.strip():
        return jsonify({"success": False, "error": "Send the OCR text of a prescription.",
                        "code": "invalid_text"}), 400
    if len(text) > MAX_TEXT:
        return jsonify({"success": False, "error": "That text is too long to analyse.",
                        "code": "text_too_long"}), 413

    try:
        result = analyse_text(
            text,
            patient_name if isinstance(patient_name, str) else None,
            language if isinstance(language, str) else None,
        )
    except (OSError, ValueError, sqlite3.Error):
        return jsonify({"success": False,
                        "error": "The medicine database is unavailable, so the check could not run.",
                        "code": "analysis_unavailable"}), 503

    return jsonify(result)
