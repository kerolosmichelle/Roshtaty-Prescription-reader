"""واجهة الـ provider الواحدة (القسم 4 من المواصفات).

كل provider بيفتح كلاس واحد بياخد (image_bytes, prompt) وبيرجع
(raw_text, error, latency_ms). الفروق بين الخدمات بتتحصر في الملف بتاعها.
"""

from __future__ import annotations

import abc
import asyncio
import random
import time
from dataclasses import dataclass
from typing import Any

import httpx

# أخطاء بتتستاهل إعادة محاولة، وأخطاء لأ (القسم 9)
RETRY_STATUSES = {429, 500, 502, 503}
NO_RETRY_STATUSES = {400, 401, 403, 404, 422}
MAX_RETRIES = 2
BACKOFF_SECONDS = (2.0, 8.0)
CIRCUIT_FAILURES = 3
CIRCUIT_COOLDOWN_S = 15 * 60


class ErrorKind:
    QUOTA = "quota"
    KEY = "key"
    REQUEST = "request"
    SERVICE = "service"
    NETWORK = "network"
    PARSE = "parse"
    UNKNOWN = "unknown"


def classify_status(status: int) -> str:
    if status == 429:
        return ErrorKind.QUOTA
    if status in (401, 403):
        return ErrorKind.KEY
    if status in NO_RETRY_STATUSES:
        return ErrorKind.REQUEST
    if status in RETRY_STATUSES or status >= 500:
        return ErrorKind.SERVICE
    return ErrorKind.UNKNOWN


def should_retry(kind: str) -> bool:
    return kind in {ErrorKind.QUOTA, ErrorKind.SERVICE, ErrorKind.NETWORK}


@dataclass
class ProviderResult:
    provider: str
    model: str
    raw_text: str | None = None
    error: str | None = None
    error_kind: str | None = None
    latency_ms: int = 0
    http_status: int | None = None

    @property
    def ok(self) -> bool:
        return self.error is None and bool(self.raw_text)

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.provider,
            "model": self.model,
            "ok": self.ok,
            "latency_ms": self.latency_ms,
            "error": self.error,
            "error_kind": self.error_kind,
            "http_status": self.http_status,
        }


class CircuitBreaker:
    """3 فشل متتالي: provider بيتشال من الدورة 15 دقيقة وبيرجع لوحده."""

    def __init__(self, failures: int = CIRCUIT_FAILURES, cooldown_s: int = CIRCUIT_COOLDOWN_S):
        self.failures = failures
        self.cooldown_s = cooldown_s
        self._consecutive = 0
        self._open_until = 0.0

    @property
    def is_open(self) -> bool:
        return time.time() < self._open_until

    def record_success(self) -> None:
        self._consecutive = 0
        self._open_until = 0.0

    def record_failure(self) -> None:
        self._consecutive += 1
        if self._consecutive >= self.failures:
            self._open_until = time.time() + self.cooldown_s
            self._consecutive = 0

    def state(self) -> dict[str, Any]:
        return {
            "open": self.is_open,
            "opens_in_s": max(0, int(self._open_until - time.time())),
        }


class Provider(abc.ABC):
    name: str = "provider"
    model: str = ""
    supports_images: bool = True

    def __init__(self, timeout_s: int = 60):
        self.timeout_s = timeout_s
        self.circuit = CircuitBreaker()
        self.last_success: str | None = None
        self.last_failure: str | None = None
        self.last_error: str | None = None

    # --- حالة الـ provider (بتتقرا من /api/v1/health) ---
    def configured(self) -> bool:
        """هل المفتاح موجود؟ لو مش موجود، الـ adapter بيفشل برسالة واضحة."""
        return True

    def unavailable_reason(self) -> str | None:
        if not self.configured():
            return (
                f"{self.name}: المفتاح مش موجود في .env. "
                "ضيف المفتاح بتاعه وشغّل السيرفر تاني، أو خلي MOCK_MODE=auto."
            )
        if self.circuit.is_open:
            return f"{self.name}: متوقف مؤقتًا بعد فشل متكرر، بيرجع لوحده"
        return None

    def available(self) -> bool:
        return self.unavailable_reason() is None

    def health(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "model": self.model,
            "configured": self.configured(),
            "available": self.available(),
            "unavailable_reason": self.unavailable_reason(),
            "last_success": self.last_success,
            "last_failure": self.last_failure,
            "last_error": self.last_error,
            "circuit": self.circuit.state(),
        }

    # --- التنفيذ ---
    async def read(
        self,
        image_bytes: bytes,
        prompt: str,
        example_images: list[bytes] | None = None,
    ) -> ProviderResult:
        if not self.configured():
            return ProviderResult(
                provider=self.name,
                model=self.model,
                error=self.unavailable_reason() or "not configured",
                error_kind=ErrorKind.KEY,
            )
        if self.circuit.is_open:
            return ProviderResult(
                provider=self.name,
                model=self.model,
                error="circuit open after repeated failures",
                error_kind=ErrorKind.SERVICE,
            )

        started = time.monotonic()
        attempt = 0
        last: ProviderResult | None = None
        while attempt <= MAX_RETRIES:
            result = await self._call(image_bytes, prompt, example_images or [])
            result.latency_ms = int((time.monotonic() - started) * 1000)
            if result.ok:
                self.circuit.record_success()
                self.last_success = _now()
                return result
            last = result
            kind = result.error_kind or ErrorKind.UNKNOWN
            if not should_retry(kind) or attempt == MAX_RETRIES:
                break
            wait = BACKOFF_SECONDS[min(attempt, len(BACKOFF_SECONDS) - 1)]
            wait += random.uniform(0, 0.5)
            await asyncio.sleep(wait)
            attempt += 1

        assert last is not None
        self.circuit.record_failure()
        self.last_failure = _now()
        self.last_error = last.error
        return last

    @abc.abstractmethod
    async def _call(
        self, image_bytes: bytes, prompt: str, example_images: list[bytes]
    ) -> ProviderResult:
        """استدعاء واحد للخدمة، من غير retries."""

    # --- أدوات مشتركة ---
    async def _post(
        self,
        url: str,
        json_body: dict[str, Any],
        headers: dict[str, str],
    ) -> tuple[int | None, Any, str | None, str | None]:
        try:
            async with httpx.AsyncClient(timeout=self.timeout_s) as client:
                response = await client.post(url, json=json_body, headers=headers)
        except httpx.TimeoutException:
            return None, None, "timeout", ErrorKind.NETWORK
        except httpx.HTTPError as exc:
            return None, None, f"network error: {exc.__class__.__name__}", ErrorKind.NETWORK
        if response.status_code >= 400:
            kind = classify_status(response.status_code)
            snippet = response.text[:300].replace("\n", " ")
            return response.status_code, None, f"HTTP {response.status_code}: {snippet}", kind
        try:
            return response.status_code, response.json(), None, None
        except ValueError:
            return response.status_code, None, "response is not JSON", ErrorKind.SERVICE


def _now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class MissingKeyError(RuntimeError):
    """مفتاح الـ provider مش موجود: رسالة واضحة للمستخدم، والسيرفر بيفضل شغال."""
