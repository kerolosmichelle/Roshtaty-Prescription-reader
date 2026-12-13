"""تجهيزات الاختبارات: كلها بتشتغل بالـ mock provider، من غير مفتاح ومن غير شبكة."""

from __future__ import annotations

import io
import random
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFilter

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app as fastapi_app  # noqa: E402

MEDS_DB = BASE_DIR / "app" / "data" / "medicines.db"


def make_image(*, blur: int = 0, ink_rows: int = 14, size=(1200, 900), seed: int = 11) -> bytes:
    """صورة اصطناعية (مش روشتة حقيقية) بتعدي فحص الوضوء."""
    image = Image.new("RGB", size, (200, 197, 188))
    draw = ImageDraw.Draw(image)
    random.seed(seed)
    y = 70
    for _ in range(ink_rows):
        x = 70
        while x < size[0] - 90:
            width = random.randint(16, 34)
            draw.line((x, y, x + width, y + random.randint(-10, 10)), fill=(26, 26, 32), width=8)
            draw.arc((x, y - 12, x + width, y + 12), 0, 300, fill=(26, 26, 32), width=6)
            x += width + random.randint(8, 16)
        y += max(40, (size[1] - 100) // max(1, ink_rows))
    pixels = image.load()
    for _ in range(20000):
        px = random.randint(0, size[0] - 1)
        py = random.randint(0, size[1] - 1)
        r, g, b = pixels[px, py]
        k = random.randint(-14, 14)
        pixels[px, py] = (max(0, min(255, r + k)), max(0, min(255, g + k)), max(0, min(255, b + k)))
    if blur:
        image = image.filter(ImageFilter.GaussianBlur(blur))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def make_blank_image() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (900, 700), (250, 250, 250)).save(buffer, format="JPEG")
    return buffer.getvalue()


@pytest.fixture
def client(tmp_path, monkeypatch):
    """عميل ببيئة معزولة: كاش ومكتبة أمثلة وجلسات في مجلد مؤقت."""

    def build(variant: str = "split", mock_mode: str = "on") -> TestClient:
        monkeypatch.setenv("MOCK_MODE", mock_mode)
        monkeypatch.setenv("MOCK_VARIANT", variant)
        monkeypatch.setenv("CACHE_DIR", str(tmp_path / "cache"))
        monkeypatch.setenv("EXAMPLES_DIR", str(tmp_path / "examples"))
        monkeypatch.setenv("SESSIONS_DIR", str(tmp_path / "sessions"))
        monkeypatch.setenv("MEDS_DB_PATH", str(MEDS_DB))
        monkeypatch.setenv("CONSENSUS_MIN", "2")
        monkeypatch.setenv("MAX_EXAMPLES", "3")
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
        monkeypatch.delenv("CLOUDFLARE_API_TOKEN", raising=False)
        return TestClient(fastapi_app)

    return build


@pytest.fixture
def post_image(client):
    def _post(image_bytes: bytes, variant: str = "split", **form):
        with client(variant) as api:
            files = {"image": ("rx.png", image_bytes, "image/png")}
            return api.post("/api/v1/read", files=files, data=form)
    return _post
