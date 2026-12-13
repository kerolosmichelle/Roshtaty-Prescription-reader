"""Cloudflare Workers AI: حصة يومية بالـ neuron (القسم 4 و9).

تنسيق الطلب هنا مبني على توثيق Workers AI (prompt + image كـ bytes).
تكلفة الصورة بالـ neuron مش منشورة، فالحصة اليومية بتتسجل في /api/v1/health
وبتتقاس من لوحة التحكم بعد أول 10 صور.
"""

from __future__ import annotations

from typing import Any

from app.providers.base import ErrorKind, Provider, ProviderResult

ENDPOINT = "https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}"


class CloudflareProvider(Provider):
    name = "cloudflare"

    def __init__(self, account_id: str, api_token: str, model: str, timeout_s: int = 60):
        super().__init__(timeout_s=timeout_s)
        self.account_id = account_id.strip()
        self.api_token = api_token.strip()
        self.model = model

    def configured(self) -> bool:
        return bool(self.account_id and self.api_token)

    async def _call(
        self, image_bytes: bytes, prompt: str, example_images: list[bytes]
    ) -> ProviderResult:
        # Workers AI بياخد صورة واحدة لكل طلب، فصور الأمثلة بتتبعت نص بس
        body: dict[str, Any] = {
            "prompt": prompt,
            "image": list(image_bytes),
        }
        status, payload, error, kind = await self._post(
            ENDPOINT.format(account=self.account_id, model=self.model),
            body,
            {"Authorization": f"Bearer {self.api_token}", "Content-Type": "application/json"},
        )
        if error:
            return ProviderResult(self.name, self.model, error=error, error_kind=kind, http_status=status)

        result = payload.get("result") if isinstance(payload, dict) else None
        text = None
        if isinstance(result, dict):
            text = result.get("response") or result.get("description") or result.get("text")
        elif isinstance(result, str):
            text = result
        if not text or not str(text).strip():
            errors = payload.get("errors") if isinstance(payload, dict) else None
            return ProviderResult(
                self.name, self.model, error=f"unexpected Cloudflare response: {errors}",
                error_kind=ErrorKind.SERVICE, http_status=status,
            )
        return ProviderResult(self.name, self.model, raw_text=str(text), http_status=status)
