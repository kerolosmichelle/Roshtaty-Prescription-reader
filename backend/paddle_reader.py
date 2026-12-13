"""Local PaddleOCR models used for prescription images."""

from functools import lru_cache
from importlib.util import find_spec
from threading import Lock

from ocr import load_image


RECOGNIZERS = {
    "paddle-en": ("eng", "PP-OCRv6_small_rec"),
    "paddle-ar": ("ara", "arabic_PP-OCRv5_mobile_rec"),
}
_inference_lock = Lock()


def paddle_available():
    return find_spec("paddle") is not None and find_spec("paddleocr") is not None


@lru_cache(maxsize=len(RECOGNIZERS))
def _pipeline(model):
    from paddleocr import PaddleOCR

    return PaddleOCR(
        device="cpu",
        enable_mkldnn=False,
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        text_detection_model_name="PP-OCRv6_small_det",
        text_recognition_model_name=model,
        text_det_limit_side_len=1600,
        text_det_limit_type="max",
    )


def read_paddle_prescription(image_path, engine):
    language, model = RECOGNIZERS[engine]
    image = load_image(image_path)

    with _inference_lock:
        result = _pipeline(model).predict(image)[0]

    lines = [
        (text.strip(), float(score))
        for text, score in zip(result["rec_texts"], result["rec_scores"])
        if text.strip()
    ]
    confidence = round(100 * sum(score for _, score in lines) / len(lines), 1) if lines else 0.0
    return {
        "text": "\n".join(text for text, _ in lines),
        "confidence": confidence,
        "word_count": sum(len(text.split()) for text, _ in lines),
        "language": language,
    }
