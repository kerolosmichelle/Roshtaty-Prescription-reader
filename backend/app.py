"""Flask API for the Roshtaty prescription reader.

Serves the single-page frontend and exposes an OCR endpoint that returns the
raw text plus a structured list of medicines.
"""

import os
import shutil
import sqlite3
import tempfile
import time
import uuid

import pytesseract
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from PIL import UnidentifiedImageError
from werkzeug.exceptions import RequestEntityTooLarge

from ocr import LANGUAGE, available_languages, read_prescription, resolve_languages
from paddle_reader import RECOGNIZERS, paddle_available, read_paddle_prescription
from parser import parse_prescription
from medicines_lookup import lookup, normalize
import rx_bot
try:
    from services.medicine_matcher import MedicineMatcher
except Exception as e:
    MedicineMatcher = None
    print(f"Medicine matcher not available: {e}")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FRONTEND_DIR = os.path.normpath(os.path.join(BASE_DIR, "..", "frontend"))
UPLOAD_FOLDER = (
    os.path.join(tempfile.gettempdir(), "roshtaty-uploads")
    if os.environ.get("VERCEL") or os.environ.get("AWS_LAMBDA_FUNCTION_NAME")
    else os.path.join(BASE_DIR, "uploads")
)

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "bmp", "tif", "tiff", "webp"}
MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "10"))

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app = Flask(__name__, static_folder=FRONTEND_DIR, static_url_path="")
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024
CORS(app)

try:
    from api.v1.routes.medicines import api_v1
    app.register_blueprint(api_v1)
    try:
        from api.v1.routes.safety import safety_bp
        app.register_blueprint(safety_bp)
    except Exception as e2:
        print(f"safety not registered: {e2}")
    try:
        from api.v1.routes.analysis import analysis_bp
        app.register_blueprint(analysis_bp)
    except Exception as e3:
        print(f"analysis not registered: {e3}")
    print("API v1 registered")
except Exception as e:
    print(f"API v1 not registered: {e}")


def _error(message, status=400, code=None):
    return jsonify({"success": False, "error": message, "code": code}), status


def _extension(filename):
    return os.path.splitext(filename)[1].lstrip(".").lower()


@app.route("/", methods=["GET"])
def home():
    index = os.path.join(FRONTEND_DIR, "index.html")
    if os.path.exists(index):
        return send_from_directory(FRONTEND_DIR, "index.html")
    return jsonify({"message": "Roshtaty OCR API is running"})


@app.route("/api/health", methods=["GET"])
def health():
    engines = ["tesseract"] if tesseract_available() else []
    if paddle_available():
        engines.extend(RECOGNIZERS)
    if rx_bot.available():
        engines.append("telegram")
    return jsonify(
        {
            "success": True,
            "status": "ok",
            "ocr_language": LANGUAGE,
            "ocr_languages": sorted(available_languages()),
            "ocr_engines": engines,
            "max_upload_mb": MAX_UPLOAD_MB,
        }
    )


def tesseract_available():
    return bool(shutil.which(pytesseract.pytesseract.tesseract_cmd))


def _apply_confirmed_candidates(medicines, candidates_by_line):
    """Use a unique exact brand label; keep the parser's unmodified dosing fields."""
    fallback = []
    for medicine in medicines:
        name = normalize(medicine["name"])
        candidates = candidates_by_line.get(medicine["raw"], ())
        named = [row for row in candidates if row["match_type"] == "exact"
                 and row["matched_on"] == "brand"
                 and (name == normalize(row["matched_text"])
                      or name.startswith(normalize(row["matched_text"]) + " "))]
        confirmed = [row for row in named if row["strength_confirmed"] and row["form_confirmed"]]
        identities = {(normalize(row["brand_name"]), row["strength"], row["dosage_form"]): row
                      for row in confirmed}
        if len(identities) == 1:
            row = next(iter(identities.values()))
            medicine["database_match"] = {"brand_name": row["brand_name"], "tier": row["tier"]}
        else:
            fallback.append(medicine)
    return fallback


@app.route("/bridge/<path:name>", methods=["GET"])
def bridge_asset(name):
    """rx_render.js and rx_render.css, served from the bridge folder as they are."""
    return send_from_directory(os.path.join(BASE_DIR, "..", "bridge", "web"), name)


@app.route("/medicine-lookup", methods=["GET"])
def lookup_page():
    return send_from_directory(FRONTEND_DIR, "medicine-lookup.html")


@app.route("/api/medicines/lookup", methods=["POST"])
def lookup_medicines_api():
    payload = request.get_json(silent=True)
    text = payload.get("text") if isinstance(payload, dict) else None
    if not isinstance(text, str) or not text.strip() or len(text) > 200:
        return _error("Send 1 to 200 characters of medicine text.", 400, "invalid_text")
    try:
        return jsonify({"success": True, "candidates": lookup(text),
                        "notice": "Search candidates only. Verify against the original prescription."})
    except (OSError, ValueError, sqlite3.Error):
        app.logger.exception("Medicine lookup unavailable")
        return _error("Medicine lookup is temporarily unavailable.", 503, "lookup_unavailable")


def _extract_with_bot(file, extension, started):
    """Send the photo to the Instinct bot over Telegram and use its answer.

    Same envelope as the OCR path, so the page, the history and the exports
    keep working, plus `rx`: the parsed answer the six-column table draws. When
    the answer is not in the agreed shape, rx["ok"] is False and raw_text holds
    the bot's own words, which is what the page shows instead.
    """
    if not rx_bot.available():
        return _error(rx_bot.unavailable_reason(), 503, "ocr_engine_unavailable")

    filename = f"{uuid.uuid4().hex}.{extension}"
    image_path = os.path.join(UPLOAD_FOLDER, filename)
    file.save(image_path)
    try:
        answer = rx_bot.ask(image_path)
    except rx_bot.BotBusy as exc:
        return _error(str(exc), 429, "bot_busy")
    except rx_bot.BotTimeout as exc:
        return _error(str(exc), 504, "bot_timeout")
    except rx_bot.BotUnavailable as exc:
        return _error(str(exc), 503, "ocr_engine_unavailable")
    except rx_bot.BotError as exc:
        return _error(str(exc), 502, "bot_error")
    finally:
        if os.path.exists(image_path):
            try:
                os.remove(image_path)
            except OSError:
                pass

    return jsonify(
        {
            "success": True,
            "filename": file.filename,
            "raw_text": answer["raw"],
            "ocr_engine": "telegram",
            "confidence": 0,
            "word_count": len(answer["raw"].split()),
            "language": "auto",
            "page_confidence": "high",
            "low_confidence": False,
            "medicines": answer["medicines"],
            "patient": {},
            "rx": answer["rx"],
            "processing_ms": round((time.perf_counter() - started) * 1000),
        }
    )


@app.route("/extract-text", methods=["POST"])
@app.route("/api/extract", methods=["POST"])
def extract_text_api():
    started = time.perf_counter()

    if "image" not in request.files:
        return _error("No image provided. Send the file as form field 'image'.", 400, "missing_file")

    file = request.files["image"]

    if not file.filename:
        return _error("No file selected.", 400, "empty_filename")

    extension = _extension(file.filename)
    if extension not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
        return _error(f"Unsupported file type. Allowed: {allowed}.", 415, "unsupported_type")

    engine = request.form.get("ocr_engine", "tesseract")
    if engine == "telegram":
        return _extract_with_bot(file, extension, started)
    if engine != "tesseract" and engine not in RECOGNIZERS:
        return _error("Choose a supported OCR engine.", 400, "unsupported_ocr_engine")
    if engine in RECOGNIZERS and not paddle_available():
        return _error(
            "PaddleOCR is unavailable. Choose Tesseract or install the PaddleOCR dependencies.",
            503,
            "ocr_engine_unavailable",
        )

    if engine == "tesseract" and not tesseract_available():
        return _error("Tesseract is not installed in this environment. Use the text-only lookup for this trial.",
                      503, "ocr_engine_unavailable")

    # Which script to read: "ar", "arabic", "eng+ara", or nothing for the
    # default. Checked before any work so an unavailable language is a clean 400.
    language = (
        request.form.get("language")
        or request.form.get("ocr_language")
        or request.form.get("lang")
    )
    try:
        resolve_languages(language)
    except ValueError as exc:
        return _error(str(exc), 400, "unsupported_language")

    filename = f"{uuid.uuid4().hex}.{extension}"
    image_path = os.path.join(UPLOAD_FOLDER, filename)
    file.save(image_path)

    try:
        if engine == "tesseract":
            ocr_result = read_prescription(image_path, language)
        else:
            ocr_result = read_paddle_prescription(image_path, engine)

        raw_text = ocr_result["text"]
        if not raw_text:
            return _error(
                "No readable text was found. Try a sharper, well-lit photo.",
                422,
                "no_text",
            )

        # Consult the read-only index before invoking the existing parser. This
        # returns suggestions, not dosing, and never substitutes ambiguous rows.
        try:
            candidates_by_line = {
                line: lookup(line)
                for line in dict.fromkeys(s.strip()[:300] for s in raw_text.splitlines()[:24])
                if line
            }
        except (OSError, ValueError, sqlite3.Error):
            app.logger.exception("Medicine lookup unavailable; using existing parser")
            candidates_by_line = {}

        parsed = parse_prescription(raw_text)
        medicines = parsed["medicines"]
        fallback = _apply_confirmed_candidates(medicines, candidates_by_line)
        try:
            if fallback and MedicineMatcher is not None:
                matcher = MedicineMatcher()
                try:
                    replacements = iter(matcher.enrich_medicines(fallback))
                    fallback_ids = {id(medicine) for medicine in fallback}
                    medicines = [next(replacements) if id(medicine) in fallback_ids else medicine
                                 for medicine in medicines]
                finally:
                    matcher.close()
        except Exception as e:
            app.logger.exception("Medicine matching failed")
            print(f"Medicine matching failed: {e}")

        return jsonify(
            {
                "success": True,
                "filename": file.filename,
                "raw_text": raw_text,
                "ocr_engine": engine,
                "confidence": ocr_result["confidence"],
                "word_count": ocr_result["word_count"],
                "language": ocr_result["language"],
                # "high" for a full page, "low" for a short page the reader is
                # sure of (a slip with two or three medicines). Low means every
                # line needs confirming, not that the reading is wrong.
                "page_confidence": ocr_result.get("page_confidence", "high"),
                "low_confidence": bool(ocr_result.get("low_confidence", False)),
                "medicines": medicines,
                "patient": parsed["patient"],
                "processing_ms": round((time.perf_counter() - started) * 1000),
            }
        )

    except UnidentifiedImageError:
        return _error("The uploaded file could not be opened as an image.", 422, "invalid_image")
    except ValueError as exc:
        return _error(str(exc), 422, "invalid_image")
    except Exception as exc:  # pragma: no cover - surfaced to the client
        app.logger.exception("OCR failed")
        return _error(f"OCR failed: {exc}", 500, "ocr_failed")

    finally:
        if os.path.exists(image_path):
            try:
                os.remove(image_path)
            except OSError:
                pass


@app.errorhandler(RequestEntityTooLarge)
def handle_large_file(_error_obj):
    return _error(
        f"File is too large. The limit is {MAX_UPLOAD_MB} MB.",
        413,
        "file_too_large",
    )


@app.errorhandler(404)
def handle_not_found(_error_obj):
    if request.path.startswith("/api") or request.path == "/extract-text":
        return _error("Endpoint not found.", 404, "not_found")

    # A missing static file (with an extension) is a real 404, not the SPA.
    if "." in os.path.basename(request.path):
        return _error("File not found.", 404, "not_found")

    return send_from_directory(FRONTEND_DIR, "index.html")


if __name__ == "__main__":
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "5000")),
        debug=debug,
        use_reloader=debug,
    )
