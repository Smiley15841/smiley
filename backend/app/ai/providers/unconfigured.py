from app.ai.base import (
    AIMessage,
    AIProvider,
    AIProviderNotConfiguredError,
    AIProviderStatus,
    AIResponse,
    AIToolDefinition,
)


class UnconfiguredProvider(AIProvider):
    """Explicit placeholder when no AI provider is configured."""

    def __init__(self, reason: str = "No AI provider configured. Set AI_PROVIDER in backend/.env.") -> None:
        self._reason = reason

    def is_configured(self) -> bool:
        return False

    def status(self) -> AIProviderStatus:
        return AIProviderStatus(
            provider="none",
            model="none",
            configured=False,
            is_local=False,
            free_tier_only=True,
            message=self._reason,
        )

    async def generate(
        self,
        messages: list[AIMessage],
        tools: list[AIToolDefinition] | None = None,
        temperature: float = 0.2,
    ) -> AIResponse:
        raise AIProviderNotConfiguredError(self._reason)
