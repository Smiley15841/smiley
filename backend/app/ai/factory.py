from app.ai.base import AIProvider
from app.ai.providers.gemini import GeminiFreeProvider
from app.ai.providers.ollama import OllamaProvider
from app.ai.providers.unconfigured import UnconfiguredProvider
from app.core.config import Settings


def get_ai_provider(settings: Settings) -> AIProvider:
    """Resolve the active AI provider from explicit environment configuration."""
    provider_name = settings.ai_provider.strip().lower()

    if provider_name == "gemini":
        return GeminiFreeProvider(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
        )
    if provider_name == "ollama":
        return OllamaProvider(
            base_url=settings.ollama_base_url,
            model=settings.ollama_model,
        )
    if provider_name in ("", "none", "disabled"):
        return UnconfiguredProvider()

    return UnconfiguredProvider(
        reason=f"Unsupported AI_PROVIDER '{settings.ai_provider}'. Supported: none, gemini, ollama."
    )
