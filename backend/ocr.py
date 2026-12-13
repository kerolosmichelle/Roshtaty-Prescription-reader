"""Image preprocessing and OCR for prescription images.

A prescription photo from a phone is not a scan: it arrives rotated by whatever
angle the phone was held at, shot from an angle, smaller than a scan, lit
unevenly, softened by movement, and compressed. The chain below is built for
that, in this order:

    EXIF rotation -> grayscale -> upscale to a working size -> flatten the
    lighting -> denoise -> deskew -> binarise (two ways)

then Tesseract reads the page more than once and the best reading of each line
wins, and any line that comes back unsure is read again on its own at a larger
size. Clean scans stop after the first pass, so they stay fast.
"""

import os
import re
import shutil
import time

import cv2
import numpy as np
import pytesseract
from PIL import Image, ImageOps
from pytesseract import Output

from ocr_languages import DEFAULT_LANGUAGES, installed_languages, resolve_languages

# ---------------------------------------------------------------------------
# Tesseract discovery
# ---------------------------------------------------------------------------

WINDOWS_TESSERACT_PATHS = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
)


def _configure_tesseract():
    """Point pytesseract at a local Tesseract install when it is not on PATH."""

    configured = os.environ.get("TESSERACT_CMD")
    if configured and os.path.exists(configured):
        pytesseract.pytesseract.tesseract_cmd = configured
        return

    if shutil.which("tesseract"):
        return

    for candidate in WINDOWS_TESSERACT_PATHS:
        if os.path.exists(candidate):
            pytesseract.pytesseract.tesseract_cmd = candidate
            return

    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        candidate = os.path.join(local_app_data, "Programs", "Tesseract-OCR", "tesseract.exe")
        if os.path.isfile(candidate):
            pytesseract.pytesseract.tesseract_cmd = candidate


_configure_tesseract()

def available_languages() -> set[str]:
    """Tesseract language codes installed on this machine."""
    return installed_languages()


LANGUAGE = resolve_languages()

# Words Tesseract's Arabic output can carry that no regex wants: bidi marks.
_BIDI_MARKS = str.maketrans({"\u061c": None, "\u200e": None, "\u200f": None,
                             "\u202a": None, "\u202b": None, "\u202c": None,
                             "\u202d": None, "\u202e": None, "\u2066": None,
                             "\u2067": None, "\u2068": None, "\u2069": None})

# ---------------------------------------------------------------------------
# Tunables
# ---------------------------------------------------------------------------

# Which steps run, and how hard. The defaults are the ones that measured better
# than the alternative on data/training/ocr_images; see data/training/README.md.
PIPELINE = {
    "flatten_lighting": True,
    "denoise": True,
    "sharpen": True,
    "deskew": True,
    "target_long_side": 2600,
    "max_upscale": 3.0,
}

# A page is enlarged until its long side reaches this many pixels, which puts
# A4 at roughly 300 dpi. Photos smaller than that gain the most; a photo already
# larger than it is left alone rather than enlarged further.
TARGET_LONG_SIDE = 2600
MAX_UPSCALE = 3.0

# A page whose first pass clears these is read once and no further.
GOOD_CONFIDENCE = 76.0
GOOD_WORDS = 25

# A line under this confidence is read again on its own at a larger size.
REOCR_CONFIDENCE = 72.0
REOCR_MAX_LINES = 18

# A line only counts if it looks like words at all. Confidence alone does not
# separate text from noise: on a page of cursive handwriting the reader gave
# 96% to a lone "Date" and 85% to a lone "Q", while a dim but real printed line
# can sit at 44%. What separates them is shape, so the shape test does the work
# and the confidence floor only removes lines whose text means nothing. The
# floor is 40 because on the evaluation set 40 costs no real line and 45 already
# costs one. See data/training/README.md.
LINE_MIN_CONFIDENCE = 40.0

# A page is only "readable" when the lines that survive carry real words. On the
# evaluation set the worst printed page keeps 26 words of three letters or more
# and a page of cursive handwriting keeps 7, so the floor sits between them.
PAGE_MIN_WORDS = 12

# A page under that floor is not refused outright: a pharmacist writing two
# medicines on a blank slip is an ordinary page and it carries 3 to 6 words. So
# a thin page is read again at a lower floor, and what keeps it apart from a page
# of handwriting is how sure the reader is of the few lines it has. On the
# evaluation set the printed slips come back at 93.8 to 95.8 mean line
# confidence and the handwritten page at 59, so the floor sits in the middle of
# that gap and the page is returned marked as a low-confidence reading.
THIN_PAGE_MIN_WORDS = 3
THIN_PAGE_MIN_CONFIDENCE = 75.0

# Wall-clock guard for the extra passes, in seconds. A page that has already
# spent this long keeps what it has instead of trying every variant.
PASS_BUDGET_SECONDS = 9.0


# ---------------------------------------------------------------------------
# Preprocessing
# ---------------------------------------------------------------------------

def load_image(image_path):
    """Read an image, respecting EXIF orientation, as a BGR numpy array."""

    with Image.open(image_path) as image:
        image = ImageOps.exif_transpose(image).convert("RGB")
        rgb = np.array(image)

    return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)


def _upscale(gray):
    """Enlarge a small photo to a size Tesseract reads well. Returns (image, scale)."""

    height, width = gray.shape[:2]
    longest = max(height, width)
    if longest <= 0:
        return gray, 1.0

    target = float(PIPELINE.get("target_long_side", TARGET_LONG_SIDE))
    scale = target / longest
    scale = max(1.0, min(scale, float(PIPELINE.get("max_upscale", MAX_UPSCALE))))

    if abs(scale - 1.0) < 0.02:
        return gray, 1.0

    enlarged = cv2.resize(
        gray,
        (int(round(width * scale)), int(round(height * scale))),
        interpolation=cv2.INTER_CUBIC,
    )
    return enlarged, scale


def _flatten_lighting(gray):
    """Divide the page by its own blurred background, removing shadows and lamps.

    A phone photo is rarely lit evenly. The ink stays dark and the paper stays
    light in every corner once the slow brightness change is divided out, which
    is what lets one threshold work across the whole page.
    """

    height, width = gray.shape[:2]
    scale = 480.0 / max(height, width)
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)

    kernel = max(9, int(min(small.shape[:2]) * 0.06) | 1)
    background = cv2.morphologyEx(small, cv2.MORPH_CLOSE, np.ones((kernel, kernel), np.uint8))
    background = cv2.GaussianBlur(background, (0, 0), kernel / 4.0)
    background = cv2.resize(background, (width, height), interpolation=cv2.INTER_LINEAR)

    flattened = cv2.divide(gray, np.maximum(background, 1), scale=255)
    return flattened


def _denoise(gray):
    """Soften sensor grain without smearing thin strokes."""

    return cv2.fastNlMeansDenoising(gray, None, 7, 7, 21)


def _sharpen(gray):
    """Put back the edge contrast the denoise step and the lens took away."""

    blurred = cv2.GaussianBlur(gray, (0, 0), 1.0)
    return cv2.addWeighted(gray, 1.6, blurred, -0.6, 0)


def _skew_angle(gray):
    """Estimate how far the page is rotated, in degrees, from the ink itself."""

    height, width = gray.shape[:2]
    scale = 700.0 / max(height, width)
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    edges = cv2.Canny(small, 50, 150, apertureSize=3)

    lines = cv2.HoughLinesP(
        edges,
        1,
        np.pi / 180,
        threshold=max(40, int(small.shape[1] * 0.12)),
        minLineLength=max(30, int(small.shape[1] * 0.25)),
        maxLineGap=12,
    )

    angles = []
    if lines is not None:
        for x1, y1, x2, y2 in np.asarray(lines).reshape(-1, 4):
            angle = np.degrees(np.arctan2(y2 - y1, x2 - x1))
            if abs(angle) <= 15:
                angles.append(angle)

    if len(angles) >= 5:
        return float(np.median(angles))

    # No ruled lines to measure: the ink block's own bounding box still shows it.
    binary = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
    points = cv2.findNonZero(binary)
    if points is None or len(points) < 50:
        return 0.0

    (_, _), (rect_width, rect_height), rect_angle = cv2.minAreaRect(points)
    if rect_width < rect_height:
        rect_angle += 90.0
    if abs(rect_angle) > 15:
        return 0.0
    return float(rect_angle)


def _rotate(image, angle):
    if abs(angle) < 0.3:
        return image

    height, width = image.shape[:2]
    matrix = cv2.getRotationMatrix2D((width / 2.0, height / 2.0), angle, 1.0)
    return cv2.warpAffine(
        image,
        matrix,
        (width, height),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )


def _binarise(gray):
    """Two ways of turning the page into ink and paper."""

    block = max(31, int(min(gray.shape[:2]) * 0.03) | 1)
    adaptive = cv2.adaptiveThreshold(
        gray,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        block,
        11,
    )
    otsu = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
    return adaptive, otsu


def prepare(image_path):
    """Run the whole preprocessing chain.

    Returns a dict with the deskewed grayscale page at its native size, the
    enlarged working copies Tesseract reads, the scale between them, and the
    angle that was corrected.
    """

    image = load_image(image_path)
    if image is None or image.size == 0:
        raise ValueError("Could not read image")

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    prepared_gray = _flatten_lighting(gray) if PIPELINE.get("flatten_lighting", True) else gray
    if PIPELINE.get("denoise", True):
        prepared_gray = _denoise(prepared_gray)
    if PIPELINE.get("sharpen", True):
        prepared_gray = _sharpen(prepared_gray)

    angle = _skew_angle(prepared_gray) if PIPELINE.get("deskew", True) else 0.0
    base = _rotate(prepared_gray, angle)

    working, scale = _upscale(base)
    adaptive, otsu = _binarise(working)

    return {
        "base": base,
        "scale": scale,
        "angle": angle,
        "variants": {"adaptive": adaptive, "otsu": otsu},
    }


# ---------------------------------------------------------------------------
# OCR
# ---------------------------------------------------------------------------

_WORD = re.compile(r"[^\W\d_]{3,}", re.UNICODE)


def _content_words(text):
    """Words of three letters or more: what is left when noise is stripped."""

    return _WORD.findall(text)


def _line_carries_text(line):
    """Is this line words, or is it the debris a page leaves behind?

    A prescription line has letters in it and at least one real word. A ruled
    line, a stray mark, a single glyph or a row of punctuation does not, however
    confident Tesseract was about it.
    """

    text = line["text"].strip()
    if len(text) < 3:
        return False

    letters = sum(1 for character in text if character.isalpha())
    visible = sum(1 for character in text if not character.isspace())
    if visible and letters / visible < 0.5:
        return False

    return bool(_content_words(text))


def _ocr_lines(image, psm, lang=None):
    """One Tesseract pass, returned as lines with their own confidence and box."""

    data = pytesseract.image_to_data(
        image,
        lang=lang or LANGUAGE,
        config=f"--oem 3 --psm {psm}",
        output_type=Output.DICT,
    )

    grouped = {}
    for index, text in enumerate(data["text"]):
        text = text.strip()
        if not text:
            continue

        key = (data["block_num"][index], data["par_num"][index], data["line_num"][index])
        entry = grouped.setdefault(
            key,
            {"words": [], "confidences": [], "top": data["top"][index], "bottom": 0, "left": data["left"][index]},
        )
        entry["words"].append(text)
        entry["top"] = min(entry["top"], data["top"][index])
        entry["bottom"] = max(entry["bottom"], data["top"][index] + data["height"][index])
        entry["left"] = min(entry["left"], data["left"][index])
        entry["right"] = max(entry.get("right", 0), data["left"][index] + data["width"][index])

        confidence = float(data["conf"][index])
        if confidence >= 0:
            # Longer words carry more of the line, so weight them a little more.
            entry["confidences"].extend([confidence] * min(len(text), 8))

    lines = []
    for key in sorted(grouped):
        entry = grouped[key]
        confidences = entry["confidences"]
        lines.append(
            {
                "text": " ".join(entry["words"]).translate(_BIDI_MARKS),
                "confidence": round(sum(confidences) / len(confidences), 1) if confidences else 0.0,
                "top": entry["top"],
                "bottom": entry["bottom"],
                "left": entry["left"],
                "right": entry.get("right", entry["left"]),
            }
        )
    return lines


def _merge_lines(passes):
    """Keep the highest-confidence reading of each line across all passes.

    Passes run on the same enlarged page, so a line sits at the same height in
    every pass. Lines are grouped by vertical position and the most confident
    reading in each group wins; that is what makes a second pass help instead of
    duplicating the page.
    """

    everything = [line for pass_lines in passes for line in pass_lines if line["text"].strip()]
    if not everything:
        return []

    heights = sorted(line["bottom"] - line["top"] for line in everything if line["bottom"] > line["top"])
    typical = heights[len(heights) // 2] if heights else 20
    tolerance = max(6.0, typical * 0.55)

    everything.sort(key=lambda line: (line["top"] + line["bottom"]) / 2.0)
    groups = []
    for line in everything:
        centre = (line["top"] + line["bottom"]) / 2.0
        if groups and abs(centre - groups[-1]["centre"]) <= tolerance:
            groups[-1]["lines"].append(line)
            group_centres = [(item["top"] + item["bottom"]) / 2.0 for item in groups[-1]["lines"]]
            groups[-1]["centre"] = sum(group_centres) / len(group_centres)
        else:
            groups.append({"centre": centre, "lines": [line]})

    merged = []
    for group in groups:
        best = max(group["lines"], key=lambda line: (line["confidence"], len(line["text"])))
        merged.append(dict(best))
    return merged


def _line_confidence(lines):
    weights = []
    for line in lines:
        confidence = line["confidence"]
        if confidence > 0:
            weights.extend([confidence] * min(len(line["text"].split()), 8))
    return round(sum(weights) / len(weights), 1) if weights else 0.0


def _reocr_line(base, scale, line, lang=None):
    """Read one line again on its own, larger, from the original pixels."""

    height, width = base.shape[:2]
    top = max(0, int(line["top"] / scale) - 6)
    bottom = min(height, int(line["bottom"] / scale) + 6)
    left = max(0, int(line["left"] / scale) - 6)
    right = min(width, int(line["right"] / scale) + 6)
    if bottom - top < 6 or right - left < 12:
        return None

    crop = base[top:bottom, left:right]
    crop = cv2.resize(crop, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
    crop = cv2.threshold(crop, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
    crop = cv2.copyMakeBorder(crop, 12, 12, 12, 12, cv2.BORDER_CONSTANT, value=255)

    try:
        data = pytesseract.image_to_data(
            crop,
            lang=lang or LANGUAGE,
            config="--oem 3 --psm 7",
            output_type=Output.DICT,
        )
    except pytesseract.TesseractNotFoundError as exc:  # pragma: no cover
        raise RuntimeError(
            "Tesseract OCR is not installed. Install it and add it to PATH."
        ) from exc

    words = [text.strip() for text in data["text"] if text.strip()]
    confidences = [float(value) for value in data["conf"] if float(value) >= 0]
    if not words:
        return None

    text = " ".join(words).translate(_BIDI_MARKS)
    confidence = round(sum(confidences) / len(confidences), 1) if confidences else 0.0
    return {"text": text, "confidence": confidence}


def read_prescription(image_path, language=None):
    """Read a prescription image and return text, per-line detail and confidence.

    `language` is what the caller asked for ("ar", "arabic", "eng+ara", ...);
    None uses the configured default.

    The first pass handles the common case: a photo that came out well stops
    there. A page that reads poorly gets more passes on the other binarisation
    and another segmentation mode, and then its unsure lines are re-read one at
    a time at a larger size. The best reading of each line is what comes back.
    """

    started = time.perf_counter()
    lang = resolve_languages(language)
    prepared = prepare(image_path)
    base = prepared["base"]
    scale = prepared["scale"]
    adaptive = prepared["variants"]["adaptive"]
    otsu = prepared["variants"]["otsu"]

    passes = []
    attempts = []

    def run(image, psm, name):
        try:
            lines = _ocr_lines(image, psm, lang)
        except pytesseract.TesseractNotFoundError as exc:
            raise RuntimeError(
                "Tesseract OCR is not installed. Install it and add it to PATH."
            ) from exc
        passes.append(lines)
        attempts.append(
            {
                "pass": name,
                "psm": psm,
                "lines": len(lines),
                "confidence": _line_confidence(lines),
            }
        )
        return lines

    first = run(adaptive, 6, "adaptive/block")
    merged = _merge_lines([first])
    first_confidence = _line_confidence(first)
    first_words = sum(len(line["text"].split()) for line in first)

    # A clean page is done after one pass.
    needs_more = first_confidence < GOOD_CONFIDENCE or first_words < GOOD_WORDS

    if needs_more and time.perf_counter() - started < PASS_BUDGET_SECONDS:
        run(otsu, 6, "otsu/block")
        run(adaptive, 4, "adaptive/columns")
        merged = _merge_lines(passes)

    if _line_confidence(merged) < GOOD_CONFIDENCE and time.perf_counter() - started < PASS_BUDGET_SECONDS:
        # Sparse text: prescriptions are short lines with white space between.
        run(otsu, 11, "otsu/sparse")
        merged = _merge_lines(passes)

    # Debris is not worth reading again, and it must not raise the page number.
    merged = [line for line in merged if _line_carries_text(line)]

    # Read the unsure lines again, one at a time, larger.
    unsure = [line for line in merged if line["confidence"] < REOCR_CONFIDENCE]
    if unsure:
        unsure.sort(key=lambda line: (line["confidence"], -len(line["text"])))
        for line in unsure[:REOCR_MAX_LINES]:
            if time.perf_counter() - started > PASS_BUDGET_SECONDS + 6:
                break
            better = _reocr_line(base, scale, line, lang)
            if better and better["confidence"] > line["confidence"] + 2:
                line["text"] = better["text"]
                line["confidence"] = better["confidence"]
                line["reocr"] = True

    merged = [line for line in merged if line["confidence"] >= LINE_MIN_CONFIDENCE]
    merged.sort(key=lambda line: (line["top"], line["left"]))

    content_words = sum(len(_content_words(line["text"])) for line in merged)
    confidence = _line_confidence(merged)

    if content_words >= PAGE_MIN_WORDS:
        page_confidence = "high"
    elif content_words >= THIN_PAGE_MIN_WORDS and confidence >= THIN_PAGE_MIN_CONFIDENCE:
        # A short page the reader is sure of: a slip with two or three medicines
        # on it. Returned, but nothing on it may be presented as certain.
        page_confidence = "low"
    else:
        # A page of noise is not a page that was read badly, it is a page the
        # reader could not read. Saying so keeps the matcher from inventing
        # medicines out of debris.
        page_confidence = "none"

    if page_confidence == "none":
        return {
            "text": "",
            "confidence": 0.0,
            "word_count": 0,
            "language": lang,
            "lines": [],
            "readable": False,
            "page_confidence": "none",
            "low_confidence": False,
            "content_words": content_words,
            "skew_degrees": round(prepared["angle"], 2),
            "passes": attempts,
            "processing_ms": round((time.perf_counter() - started) * 1000),
        }

    text = "\n".join(line["text"] for line in merged).strip()
    word_count = sum(len(line["text"].split()) for line in merged)

    return {
        "text": text,
        "confidence": confidence,
        "word_count": word_count,
        "language": lang,
        "readable": True,
        "page_confidence": page_confidence,
        "low_confidence": page_confidence == "low",
        "content_words": content_words,
        "lines": [
            {
                "text": line["text"],
                "confidence": line["confidence"],
                "reocr": bool(line.get("reocr")),
                "needs_confirmation": page_confidence == "low",
            }
            for line in merged
        ],
        "skew_degrees": round(prepared["angle"], 2),
        "passes": attempts,
        "processing_ms": round((time.perf_counter() - started) * 1000),
    }


def extract_text(image_path):
    """Backwards-compatible helper: return only the raw extracted text."""

    return read_prescription(image_path)["text"]
