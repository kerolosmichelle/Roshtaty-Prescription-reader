"""Telegram-bot engine for the /extract-text endpoint.

The photo goes from the user's own Telegram account to the Instinct bot and the
bot's answer comes back here. The Telegram work itself lives in ../bridge; this
file only decides whether that is usable on this machine and maps the answer
into the medicine shape the rest of the app already uses.

Nothing runs unless the bridge is set up here: without ../bridge/.env (or the
same values in the environment) and a saved Telegram session, available() is
False and the endpoint answers 503 instead of trying.
"""

import os
import sys
import threading

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BRIDGE_DIR = os.path.normpath(os.path.join(BASE_DIR, "..", "bridge"))


class BotError(RuntimeError):
    """Base error for the bot engine."""

    code = "bot_error"


class BotUnavailable(BotError):
    """The bridge is not set up on this machine, or has no Telegram session."""

    code = "bot_unavailable"


class BotBusy(BotError):
    """Another photo is still waiting for its answer."""

    code = "bot_busy"


class BotTimeout(BotError):
    """The bot did not answer in time."""

    code = "bot_timeout"


_load_lock = threading.Lock()
_loaded = False
_bridge = None
_parse_reply = None
_bridge_error_class = None
_unavailable_reason = ""


def _load():
    """Import the bridge once. Returns the Bridge instance, or None."""
    global _loaded, _bridge, _parse_reply, _bridge_error_class, _unavailable_reason

    if _bridge is not None:
        return _bridge
    if _loaded:
        return None
    with _load_lock:
        if _bridge is not None:
            return _bridge
        if _loaded:
            return None
        _loaded = True

        if not os.path.isdir(BRIDGE_DIR):
            _unavailable_reason = "فولدر bridge مش موجود جنب التطبيق."
            return None
        if BRIDGE_DIR not in sys.path:
            sys.path.insert(0, BRIDGE_DIR)
        try:
            from bridge import Bridge, BridgeError
            from rxparse import parse_reply
        except Exception as exc:  # missing file, broken install
            _unavailable_reason = f"مش قادر أحمّل كود البريدج: {exc}"
            return None
        try:
            _bridge = Bridge()
        except Exception as exc:  # no .env, no api_id, not installed
            _unavailable_reason = f"بوت تليجرام مش متظبط على الجهاز ده: {exc}"
            return None

        _parse_reply = parse_reply
        _bridge_error_class = BridgeError
        return _bridge


def available():
    """True when this machine can actually send a photo to the bot."""
    return _load() is not None


def unavailable_reason():
    _load()
    return _unavailable_reason or "بوت تليجرام مش متاح على السيرفر ده."


def ask(path):
    """Send one image and return {"raw", "rx", "medicines"}.

    Raises BotUnavailable, BotBusy, BotTimeout or BotError.
    """
    bridge = _load()
    if bridge is None:
        raise BotUnavailable(unavailable_reason())
    try:
        text = bridge.ask(path)
    except Exception as exc:
        raise _map_error(exc)
    rx = _parse_reply(text)
    return {"raw": text, "rx": rx, "medicines": _app_medicines(rx)}


def _map_error(exc):
    """Turn the bridge's errors into the four states the page knows."""
    if _bridge_error_class is not None and isinstance(exc, _bridge_error_class):
        name = type(exc).__name__
        message = str(exc)
        if name == "NoReply":
            return BotTimeout(message)
        if name == "Busy":
            return BotBusy(message)
        if name in ("NotLoggedIn", "NotConfigured", "BadImage"):
            return BotUnavailable(message)
        return BotError(message)
    return BotError(f"مشكلة في البريدج: {exc}")


def _app_medicines(rx):
    """The bot's rows already carry the app's six fields.

    instructions and raw are added as empty strings because the page and the
    CSV export read them for every medicine, whatever the engine.
    """
    rows = []
    for row in rx.get("medicines") or []:
        rows.append(
            {
                "name": row.get("name", ""),
                "strength": row.get("strength", ""),
                "form": row.get("form", ""),
                "dose": row.get("dose", ""),
                "frequency": row.get("frequency", ""),
                "duration": row.get("duration", ""),
                "instructions": "",
                "raw": "",
            }
        )
    return rows
