"""الكاش عشان الصورة ما تدفعش مرتين (القسم 9).

المفتاح = SHA-256 لبايتات الصورة بعد التجهيز + PROMPT_VERSION + provider + model.
الصورة نفسها مش بتتخزن في الكاش في وضع الخصوصية الافتراضي: JSON بس.
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any

TTL_DAYS = 30


class Cache:
    def __init__(self, directory: str | Path, ttl_days: int = TTL_DAYS, enabled: bool = True):
        self.directory = Path(directory)
        self.ttl_seconds = ttl_days * 24 * 3600
        self.enabled = enabled
        if self.enabled:
            self.directory.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def make_key(image_sha256: str, prompt_version: str, provider: str, model: str) -> str:
        material = "|".join([image_sha256, prompt_version, provider, model])
        return hashlib.sha256(material.encode("utf-8")).hexdigest()

    def _path(self, key: str) -> Path:
        return self.directory / f"{key}.json"

    def get(self, key: str) -> dict[str, Any] | None:
        if not self.enabled:
            return None
        path = self._path(key)
        if not path.exists():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return None
        if time.time() - float(payload.get("stored_at", 0)) > self.ttl_seconds:
            path.unlink(missing_ok=True)
            return None
        return payload.get("value")

    def set(self, key: str, value: dict[str, Any]) -> None:
        if not self.enabled:
            return
        payload = {"stored_at": time.time(), "value": value}
        self._path(key).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def purge_expired(self) -> int:
        if not self.enabled:
            return 0
        removed = 0
        now = time.time()
        for path in self.directory.glob("*.json"):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                path.unlink(missing_ok=True)
                removed += 1
                continue
            if now - float(payload.get("stored_at", 0)) > self.ttl_seconds:
                path.unlink(missing_ok=True)
                removed += 1
        return removed
