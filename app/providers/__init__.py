"""اختيار الـ providers اللي هتشتغل.

مفيش أي مفتاح في الكود. كل provider ليه متغير بيئة خاص بيه، ولو المفتاح مش
موجود الـ adapter بيفشل برسالة واضحة والسيرفر بيفضل شغال.
"""

from __future__ import annotations

from app.config import Settings
from app.providers.base import ErrorKind, Provider, ProviderResult
from app.providers.cloudflare import CloudflareProvider
from app.providers.gemini import GeminiProvider
from app.providers.mock import MockProvider, mock_providers
from app.providers.openrouter import OpenRouterProvider

__all__ = [
    "Provider",
    "ProviderResult",
    "ErrorKind",
    "GeminiProvider",
    "OpenRouterProvider",
    "CloudflareProvider",
    "MockProvider",
    "mock_providers",
    "build_providers",
    "provider_status",
]


def build_providers(settings: Settings) -> list[Provider]:
    """الـ providers الجاهزة. الترتيب ثابت عشان اللوج والتقييم يبقوا مقروئين."""
    providers: list[Provider] = []
    if settings.gemini_api_key:
        providers.append(
            GeminiProvider(settings.gemini_api_key, settings.gemini_model, settings.request_timeout_s)
        )
    if settings.openrouter_api_key:
        for model in settings.openrouter_models:
            providers.append(
                OpenRouterProvider(settings.openrouter_api_key, model, settings.request_timeout_s)
            )
    if settings.cloudflare_account_id and settings.cloudflare_api_token:
        providers.append(
            CloudflareProvider(
                settings.cloudflare_account_id,
                settings.cloudflare_api_token,
                settings.cloudflare_vision_model,
                settings.request_timeout_s,
            )
        )

    use_mock = settings.mock_mode == "on" or (settings.mock_mode == "auto" and not providers)
    if use_mock:
        return mock_providers(settings.mock_variant)
    return providers


def provider_status(providers: list[Provider]) -> list[dict]:
    return [provider.health() for provider in providers]
