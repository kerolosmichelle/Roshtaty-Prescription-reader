"""Reads the Instinct bot's prescription answer.

The bot is asked to answer in exactly this shape:

    RX_BEGIN
    {"medicines":[{"name":"","strength":"","form":"","dose":"","frequency":"","duration":""}],
     "unclear":[],"notes":""}
    RX_END

parse_reply() turns that into a dict for the page.  Anything that does not
match comes back with ok=False and the original text in "raw", so the site can
show the message instead of crashing.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List

RX_BEGIN = "RX_BEGIN"
RX_END = "RX_END"

FIELDS = ("name", "strength", "form", "dose", "frequency", "duration")

# Bidi marks and zero-width characters that Telegram or the phone keyboard add.
_INVISIBLE = re.compile("[\u200b\u200c\u200d\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff]")
_BLOCK = re.compile(r"RX_BEGIN(.*?)RX_END", re.DOTALL | re.IGNORECASE)
_FENCE = re.compile(r"^```[a-zA-Z0-9_-]*\s*|\s*```$")
_TRAILING_COMMA = re.compile(r",\s*([}\]])")


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float)):
        return str(value).strip()
    if isinstance(value, (list, tuple)):
        return " - ".join(part for part in (_text(item) for item in value) if part)
    if isinstance(value, dict):
        parts = []
        used = set()
        for key in ("name", "text", "value", "label", "medicine"):
            if key in value:
                part = _text(value[key])
                if part:
                    parts.append(part)
                used.add(key)
        for key, item in value.items():
            if key in used:
                continue
            part = _text(item)
            if part:
                parts.append(part)
        return " - ".join(parts)
    return str(value).strip()


def _empty(raw: str, error: str) -> Dict[str, Any]:
    return {"ok": False, "medicines": [], "unclear": [], "notes": "", "raw": raw, "error": error}


def _clean_block(block: str) -> str:
    block = block.strip()
    block = _FENCE.sub("", block).strip()
    if not block.startswith("{") and "{" in block:
        block = block[block.index("{"):]
    if "}" in block:
        block = block[: block.rindex("}") + 1]
    return block.strip()


def parse_reply(text: Any) -> Dict[str, Any]:
    """Return {"ok", "medicines", "unclear", "notes", "raw", "error"} and never raise."""
    raw = text if isinstance(text, str) else ("" if text is None else str(text))
    try:
        visible = _INVISIBLE.sub("", raw)
        match = _BLOCK.search(visible)
        if match is None:
            return _empty(raw, "مفيش RX_BEGIN و RX_END في الرد")
        block = _clean_block(match.group(1))
        if not block:
            return _empty(raw, "البلوك اللي بين العلامتين فاضي")

        data = None
        try:
            data = json.loads(block)
        except Exception:
            loosened = _TRAILING_COMMA.sub(r"\1", block)
            try:
                data = json.loads(loosened)
            except Exception as exc:
                return _empty(raw, "الـ JSON مش سليم: %s" % exc)

        if not isinstance(data, dict):
            return _empty(raw, "اللي بين العلامتين مش JSON object")

        medicines: List[Dict[str, str]] = []
        for item in data.get("medicines") or []:
            if isinstance(item, dict):
                row = {field: _text(item.get(field)) for field in FIELDS}
            else:
                row = {field: "" for field in FIELDS}
                row["name"] = _text(item)
            if any(row.values()):
                medicines.append(row)

        unclear_items = data.get("unclear") or []
        if not isinstance(unclear_items, (list, tuple)):
            unclear_items = [unclear_items]
        unclear = [value for value in (_text(item) for item in unclear_items) if value]

        notes = _text(data.get("notes"))
        if isinstance(data.get("notes"), list):
            notes = "\n".join(part for part in (_text(item) for item in data["notes"]) if part)

        return {
            "ok": True,
            "medicines": medicines,
            "unclear": unclear,
            "notes": notes,
            "raw": raw,
            "error": None,
        }
    except Exception as exc:  # the site must never crash on a strange answer
        return _empty(raw, "مشكلة في تحليل الرد: %s" % exc)
