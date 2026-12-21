import httpx

from app.ai.base import (
    AIMessage,
    AIProvider,
    AIProviderNotConfiguredError,
    AIProviderStatus,
    AIResponse,
    AIToolDefinition,
    AIUsage,
)


class OllamaProvider(AIProvider):
    """Optional local AI provider via Ollama (zero cloud cost, full local privacy)."""

    def __init__(self, base_url: str = "http://localhost:11434", model: str = "llama3.2") -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model.strip()

    def is_configured(self) -> bool:
        return bool(self._base_url and self._model)

    def status(self) -> AIProviderStatus:
        if not self.is_configured():
            return AIProviderStatus(
                provider="ollama",
                model=self._model or "none",
                configured=False,
                is_local=True,
                free_tier_only=True,
                message="OLLAMA_BASE_URL and OLLAMA_MODEL must be set.",
            )
        return AIProviderStatus(
            provider="ollama",
            model=self._model,
            configured=True,
            is_local=True,
            free_tier_only=True,
            message=f"Local Ollama configured at {self._base_url} (runtime reachability verified on call).",
        )

    async def generate(
        self,
        messages: list[AIMessage],
        tools: list[AIToolDefinition] | None = None,
        temperature: float = 0.2,
    ) -> AIResponse:
        if not self.is_configured():
            raise AIProviderNotConfiguredError("Ollama provider is not configured.")

        payload: dict = {
            "model": self._model,
            "stream": False,
            "options": {"temperature": temperature},
            "messages": [{"role": m.role, "content": m.content} for m in messages],
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(f"{self._base_url}/api/chat", json=payload)
            resp.raise_for_status()
            data = resp.json()

        content = (data.get("message") or {}).get("content", "")
        prompt_tokens = int(data.get("prompt_eval_count", 0))
        completion_tokens = int(data.get("eval_count", 0))
        usage = AIUsage(
            provider="ollama",
            model=self._model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
        )
        return AIResponse(content=content.strip(), usage=usage)
