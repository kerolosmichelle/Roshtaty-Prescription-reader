"""Which Tesseract languages to read, and what a request for one means.

Kept apart from ocr.py so the language rules can be tested without the imaging
libraries: this module needs nothing but the standard library and, when it is
there, pytesseract.
"""

from __future__ import annotations

import os

# What the app calls each language, and the Tesseract code it means. Arabic is
# "ara" to Tesseract; "ar" and "arabic" are what a person or a form field says.
LANGUAGE_ALIASES = {
    "en": "eng",
    "eng": "eng",
    "english": "eng",
    "ar": "ara",
    "ara": "ara",
    "arabic": "ara",
    "عربي": "ara",
    "عربية": "ara",
}

# Languages we ask for when the request does not name one. English and Arabic
# together is what an Egyptian prescription needs: Latin drug names, Arabic
# dosing. Arabic is dropped when its traineddata is not installed, so the app
# still runs on a default English-only Tesseract.
DEFAULT_LANGUAGES = ("eng", "ara")


def installed_languages() -> set[str]:
    """Tesseract language codes installed on this machine."""
    try:
        import pytesseract
    except Exception:  # pragma: no cover - pytesseract not installed
        return set()
    try:
        return set(pytesseract.get_languages(config=""))
    except Exception:  # pragma: no cover - tesseract not installed
        return set()


def resolve_languages(requested: str | None = None, installed: set[str] | None = None) -> str:
    """Turn a language request into a Tesseract language string.

    Accepts "ar", "arabic", "ara", "eng+ara", "ar+en", a comma separated list,
    or nothing at all. A language that is asked for but whose traineddata is not
    installed is an error, because silently reading Arabic as English is worse
    than saying the language is unavailable.
    """
    if installed is None:
        installed = installed_languages()

    raw = (requested or os.environ.get("OCR_LANG", "") or "").strip()

    if not raw:
        wanted = [code for code in DEFAULT_LANGUAGES if not installed or code in installed]
        return "+".join(wanted) or "eng"

    codes: list[str] = []
    missing: list[str] = []
    for token in raw.replace(",", "+").split("+"):
        token = token.strip().lower()
        if not token:
            continue
        code = LANGUAGE_ALIASES.get(token, token)
        if installed and code not in installed:
            missing.append(token)
            continue
        if code not in codes:
            codes.append(code)

    if missing:
        raise ValueError(
            "The OCR language "
            + ", ".join(sorted(set(missing)))
            + " is not installed in this Tesseract. Installed: "
            + (", ".join(sorted(installed)) or "none")
            + "."
        )
    if not codes:
        raise ValueError("Choose an OCR language.")
    return "+".join(codes)
