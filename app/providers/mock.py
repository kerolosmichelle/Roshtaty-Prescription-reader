"""Provider وهمي: بيخلي المسار كله يشتغل من غير مفتاح ومن غير شبكة.

الاختبارات بتستخدمه، وكمان التطوير المحلي: MOCK_MODE=auto مع مفيش أي مفتاح
معناها إن النظام بيشتغل بـ 3 قراءات وهمية بنفس العقد بالظبط.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from app.providers.base import ErrorKind, Provider, ProviderResult

# قراءات اصطناعية (مش روشتة حقيقية): كل واحدة بترجع RX block زي أي provider
_AUGMENTIN = {
    "name": "Augmentin",
    "strength": "1 gm",
    "form": "Tab",
    "dose": "1 tablet",
    "frequency": "1-0-1",
    "duration": "7 days",
}
_PANADOL = {
    "name": "Panadol",
    "strength": "500 mg",
    "form": "Tab",
    "dose": "1 tablet",
    "frequency": "every 6 hours",
    "duration": "",
}
_VENTOLIN = {
    "name": "Ventolin",
    "strength": "",
    "form": "Inh",
    "dose": "2 puffs",
    "frequency": "3 times daily",
    "duration": "",
}

_VARIANTS: dict[str, dict[str, dict[str, Any]]] = {
    # التلاتة شافوا نفس الحاجة
    "agree": {
        "mock-a": {"medicines": [_AUGMENTIN, _PANADOL, _VENTOLIN], "unclear": [], "notes": "synthetic"},
        "mock-b": {"medicines": [_AUGMENTIN, _PANADOL, _VENTOLIN], "unclear": [], "notes": "synthetic"},
        "mock-c": {"medicines": [_AUGMENTIN, _PANADOL, _VENTOLIN], "unclear": [], "notes": "synthetic"},
    },
    # واحد اختلف في خانة: الجدول بيطلع والتكرار بيروح unclear
    "split": {
        "mock-a": {
            "medicines": [_AUGMENTIN, _PANADOL],
            "unclear": [],
            "notes": "synthetic; date 13/12",
        },
        "mock-b": {
            "medicines": [_AUGMENTIN, _PANADOL],
            "unclear": [],
            "notes": "synthetic; date 13/12",
        },
        "mock-c": {
            "medicines": [_AUGMENTIN, {**_PANADOL, "frequency": "3 times daily"}],
            "unclear": ["Stopadol C?ld 1x3"],
            "notes": "synthetic; date 13/12",
        },
    },
    # مفيش حاجة مقروءة: الجدول فاضي وكل حاجة في صندوق unclear
    "unreadable": {
        "mock-a": {"medicines": [], "unclear": ["S?rdal?? 2mg", "Dr. name"], "notes": "الصورة مش واضحة"},
        "mock-b": {"medicines": [], "unclear": ["5?rdalud ?mg"], "notes": "not readable"},
        "mock-c": {"medicines": [], "unclear": ["Dr. A. Samir"], "notes": "الصورة مش واضحة"},
    },
}


def mock_contract(variant: str, provider_name: str) -> str:
    readings = _VARIANTS.get(variant) or _VARIANTS["split"]
    payload = readings.get(provider_name) or next(iter(readings.values()))
    return "RX_BEGIN\n" + json.dumps(payload, ensure_ascii=False) + "\nRX_END"


class MockProvider(Provider):
    """بيرجع نفس العقد من غير شبكة. بيرجع نص RX كامل عشان البارس يتجرب."""

    supports_images = True

    def __init__(
        self,
        provider_name: str,
        variant: str = "split",
        raw: str | None = None,
        fail: bool = False,
        error_kind: str = ErrorKind.SERVICE,
        latency_ms: int = 0,
    ):
        super().__init__(timeout_s=5)
        self.name = provider_name
        self.model = "mock-vision-1"
        self.variant = variant
        self._raw = raw
        self._fail = fail
        self._error_kind = error_kind
        self._latency_ms = latency_ms

    def configured(self) -> bool:
        return True

    async def _call(
        self, image_bytes: bytes, prompt: str, example_images: list[bytes]
    ) -> ProviderResult:
        if self._latency_ms:
            await asyncio.sleep(self._latency_ms / 1000)
        if self._fail:
            return ProviderResult(
                self.name,
                self.model,
                error="mock failure",
                error_kind=self._error_kind,
                latency_ms=self._latency_ms,
            )
        raw = self._raw if self._raw is not None else mock_contract(self.variant, self.name)
        return ProviderResult(self.name, self.model, raw_text=raw, latency_ms=self._latency_ms)


def mock_providers(variant: str = "split") -> list[MockProvider]:
    return [MockProvider(name, variant=variant) for name in ("mock-a", "mock-b", "mock-c")]
