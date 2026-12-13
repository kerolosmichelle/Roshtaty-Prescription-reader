"""تجهيز الصورة وفحص الوضوء (القسم 3 من المواصفات).

الفحص في المتصفح هو الأساس عشان ما ندفعش استدعاء API على صورة وحشة، والباك اند
بيعمل نفس الفحص كخط دفاع تاني (ومنه بيطلع 422 لو الصورة مرفوضة).
"""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass, field

from PIL import Image, ImageFilter, ImageOps, ImageStat, UnidentifiedImageError

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
JPEG_QUALITY = 85

# حدود الفحص المبدئية (القسم 3): نقطة بداية تتظبط على مجموعة الاختبار
BLUR_MIN = 90.0
BRIGHTNESS_MIN = 60.0
BRIGHTNESS_MAX = 210.0
GLARE_MAX_RATIO = 0.04
CONTRAST_MIN = 40.0

_QUALITY_SIDE = 800
_LAPLACIAN = (0, 1, 0, 1, -4, 1, 0, 1, 0)


class ImageRejected(ValueError):
    """الصورة مرفوضة قبل أي استدعاء API."""

    def __init__(self, code: str, message: str, details: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}


@dataclass
class PreparedImage:
    data: bytes
    mime_type: str
    width: int
    height: int
    sha256: str
    original_bytes: int
    original_format: str

    def as_dict(self) -> dict:
        return {
            "width": self.width,
            "height": self.height,
            "sha256": self.sha256,
            "bytes": len(self.data),
            "original_bytes": self.original_bytes,
            "mime_type": self.mime_type,
        }


@dataclass
class QualityReport:
    passed: bool
    metrics: dict[str, float] = field(default_factory=dict)
    warnings: list[dict] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"passed": self.passed, "metrics": self.metrics, "warnings": self.warnings}


def prepare_image(raw: bytes, max_side: int = 1600, max_mb: int = 10) -> PreparedImage:
    """تصحيح الاتجاه، تصغير، JPEG 85، ومسح كل EXIF (ده خصوصية مش تحسين)."""
    if not raw:
        raise ImageRejected("empty_file", "الملف فاضي")
    if len(raw) > max_mb * 1024 * 1024:
        raise ImageRejected(
            "too_large",
            f"الملف أكبر من {max_mb} ميجا. صغّر الصورة أو صوّرها بجودة أقل.",
            {"bytes": len(raw), "max_mb": max_mb},
        )

    try:
        with Image.open(io.BytesIO(raw)) as probe:
            original_format = (probe.format or "").upper()
            if original_format not in ALLOWED_FORMATS:
                raise ImageRejected(
                    "unsupported_format",
                    "الصيغة مش مدعومة. JPEG أو PNG أو WebP بس (لو الصورة HEIC حوّلها الأول).",
                    {"format": original_format or "unknown"},
                )
            image = ImageOps.exif_transpose(probe)
            image = image.convert("RGB")
    except UnidentifiedImageError as exc:
        raise ImageRejected("not_an_image", "الملف مش صورة") from exc
    except ImageRejected:
        raise
    except OSError as exc:
        raise ImageRejected("unreadable_image", f"مش قادرين نقرا الصورة: {exc}") from exc

    longest = max(image.size)
    if longest > max_side:
        ratio = max_side / float(longest)
        image = image.resize(
            (max(1, int(image.width * ratio)), max(1, int(image.height * ratio))),
            Image.LANCZOS,
        )

    buffer = io.BytesIO()
    # من غير exif ولا icc_profile: كل بيانات الجهاز والمكان بتتمسح هنا
    image.save(buffer, format="JPEG", quality=JPEG_QUALITY, optimize=True)
    data = buffer.getvalue()

    return PreparedImage(
        data=data,
        mime_type="image/jpeg",
        width=image.width,
        height=image.height,
        sha256=hashlib.sha256(data).hexdigest(),
        original_bytes=len(raw),
        original_format=original_format,
    )


def _percentile(histogram: list[int], fraction: float) -> int:
    total = sum(histogram)
    if total == 0:
        return 0
    target = total * fraction
    running = 0
    for value, count in enumerate(histogram):
        running += count
        if running >= target:
            return value
    return 255


def quality_report(data: bytes) -> QualityReport:
    """قرار واحد: «كمّل» أو «صوّر تاني» مع سبب مفهوم للمستخدم."""
    with Image.open(io.BytesIO(data)) as image:
        gray = image.convert("L")
        longest = max(gray.size)
        if longest > _QUALITY_SIDE:
            ratio = _QUALITY_SIDE / float(longest)
            gray = gray.resize(
                (max(1, int(gray.width * ratio)), max(1, int(gray.height * ratio))),
                Image.LANCZOS,
            )

        # offset=128 عشان لابلاسيان فيه قيم سالبة، والحواف تتقري صح
        edges = gray.filter(ImageFilter.Kernel((3, 3), _LAPLACIAN, scale=1, offset=128))
        blur = float(ImageStat.Stat(edges).var[0])
        brightness = float(ImageStat.Stat(gray).mean[0])
        histogram = gray.histogram()
        total = sum(histogram) or 1
        glare = sum(histogram[250:]) / total
        contrast = float(_percentile(histogram, 0.95) - _percentile(histogram, 0.05))

    metrics = {
        "blur_variance": round(blur, 2),
        "brightness": round(brightness, 2),
        "glare_ratio": round(glare, 4),
        "contrast": round(contrast, 2),
    }
    warnings: list[dict] = []
    if blur < BLUR_MIN:
        warnings.append(
            {"code": "blurry", "message": "الصورة مش واضحة، صوّر تاني في نور أحسن", "value": metrics["blur_variance"]}
        )
    if brightness < BRIGHTNESS_MIN:
        warnings.append({"code": "too_dark", "message": "الإضاءة ضعيفة", "value": metrics["brightness"]})
    elif brightness > BRIGHTNESS_MAX:
        warnings.append({"code": "too_bright", "message": "الإضاءة قوية أوي", "value": metrics["brightness"]})
    if glare > GLARE_MAX_RATIO:
        warnings.append({"code": "glare", "message": "فيه انعكاس على الورق", "value": metrics["glare_ratio"]})
    if contrast < CONTRAST_MIN:
        warnings.append({"code": "low_contrast", "message": "تباين ضعيف", "value": metrics["contrast"]})

    return QualityReport(passed=not warnings, metrics=metrics, warnings=warnings)
