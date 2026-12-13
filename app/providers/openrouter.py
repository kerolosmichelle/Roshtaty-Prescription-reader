"""OpenRouter: موديل واحد من عيلة واحدة، مش كل الموديلات المجانية (القسم 4)."""

from __future__ import annotations

import base64
from typing import Any

from app.providers.base import ErrorKind, Provider, ProviderResult

ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"


class OpenRouterProvider(Provider):
    name = "openrouter"

    def __init__(self, api_key: str, model: str, timeout_s: int = 60, app_name: str = "roshtaty-v2"):
        super().__init__(timeout_s=timeout_s)
        self.api_key = api_key.strip()
        self.model = model
        self.app_name = app_name
        self.quota_hits = 0

    def configured(self) -> bool:
        return bool(self.api_key)

    async def _call(
        self, image_bytes: bytes, prompt: str, example_images: list[bytes]
    ) -> ProviderResult:
        def data_url(chunk: bytes) -> str:
            return "data:image/jpeg;base64," + base64.b64encode(chunk).decode("ascii")

        content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        for example in example_images:
            content.append({"type": "image_url", "image_url": {"url": data_url(example)}})
        content.append({"type": "image_url", "image_url": {"url": data_url(image_bytes)}})
        body: dict[str, Any] = {
            "model": self.model,
            "temperature": 0,
            "max_tokens": 1500,
            "messages": [{"role": "user", "content": content}],
        }
        status, payload, error, kind = await self._post(
            ENDPOINT,
            body,
            {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "X-Title": self.app_name,
            },
        )
        if error:
            if kind == ErrorKind.QUOTA:
                self.quota_hits += 1
            return ProviderResult(self.name, self.model, error=error, error_kind=kind, http_status=status)

        try:
            text = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            return ProviderResult(
                self.name, self.model, error="unexpected OpenRouter response shape",
                error_kind=ErrorKind.SERVICE, http_status=status,
            )
        if isinstance(text, list):
            text = "".join(part.get("text", "") for part in text if isinstance(part, dict))
        if not text or not str(text).strip():
            return ProviderResult(
                self.name, self.model, error="empty text from OpenRouter",
                error_kind=ErrorKind.SERVICE, http_status=status,
            )
        return ProviderResult(self.name, self.model, raw_text=str(text), http_status=status)
