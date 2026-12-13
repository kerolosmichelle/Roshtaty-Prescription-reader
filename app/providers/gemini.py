"""Google Gemini API: صورة inline كـ base64 ونفس الـ prompt (القسم 4)."""

from __future__ import annotations

import base64
from typing import Any

from app.providers.base import ErrorKind, Provider, ProviderResult

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class GeminiProvider(Provider):
    name = "gemini"

    def __init__(self, api_key: str, model: str, timeout_s: int = 60):
        super().__init__(timeout_s=timeout_s)
        self.api_key = api_key.strip()
        self.model = model
        self.quota_hits = 0

    def configured(self) -> bool:
        return bool(self.api_key)

    async def _call(
        self, image_bytes: bytes, prompt: str, example_images: list[bytes]
    ) -> ProviderResult:
        # نص الـ prompt أولا، بعدين صور الأمثلة (لو فيه)، بعدين الصورة نفسها
        parts: list[dict[str, Any]] = [{"text": prompt}]
        for example in example_images:
            parts.append(
                {
                    "inline_data": {
                        "mime_type": "image/jpeg",
                        "data": base64.b64encode(example).decode("ascii"),
                    }
                }
            )
        parts.append(
            {
                "inline_data": {
                    "mime_type": "image/jpeg",
                    "data": base64.b64encode(image_bytes).decode("ascii"),
                }
            }
        )
        body: dict[str, Any] = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"temperature": 0, "maxOutputTokens": 1500},
        }
        status, payload, error, kind = await self._post(
            ENDPOINT.format(model=self.model),
            body,
            {"x-goog-api-key": self.api_key, "Content-Type": "application/json"},
        )
        if error:
            if kind == ErrorKind.QUOTA:
                self.quota_hits += 1
            return ProviderResult(self.name, self.model, error=error, error_kind=kind, http_status=status)

        try:
            candidates = payload.get("candidates") or []
            parts = candidates[0]["content"]["parts"]
            text = "".join(part.get("text", "") for part in parts)
        except (KeyError, IndexError, TypeError, AttributeError):
            return ProviderResult(
                self.name, self.model, error="unexpected Gemini response shape",
                error_kind=ErrorKind.SERVICE, http_status=status,
            )
        if not text.strip():
            return ProviderResult(
                self.name, self.model, error="empty text from Gemini",
                error_kind=ErrorKind.SERVICE, http_status=status,
            )
        return ProviderResult(self.name, self.model, raw_text=text, http_status=status)
