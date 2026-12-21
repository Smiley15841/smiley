import httpx

from app.ai.base import (
    AIMessage,
    AIProvider,
    AIProviderNotConfiguredError,
    AIProviderStatus,
    AIResponse,
    AIToolCall,
    AIToolDefinition,
    AIUsage,
)


class GeminiFreeProvider(AIProvider):
    """Google Gemini API (Free Tier) provider using server-side REST calls."""

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"

    def __init__(self, api_key: str, model: str = "gemini-2.5-flash") -> None:
        self._api_key = api_key.strip()
        self._model = model.strip() or "gemini-2.5-flash"

    def is_configured(self) -> bool:
        return bool(self._api_key)

    def status(self) -> AIProviderStatus:
        if not self.is_configured():
            return AIProviderStatus(
                provider="gemini",
                model=self._model,
                configured=False,
                is_local=False,
                free_tier_only=True,
                message="GEMINI_API_KEY is not set in backend/.env.",
            )
        return AIProviderStatus(
            provider="gemini",
            model=self._model,
            configured=True,
            is_local=False,
            free_tier_only=True,
            message="Google Gemini Free Tier configured (server-side key).",
        )

    async def generate(
        self,
        messages: list[AIMessage],
        tools: list[AIToolDefinition] | None = None,
        temperature: float = 0.2,
    ) -> AIResponse:
        if not self.is_configured():
            raise AIProviderNotConfiguredError("GEMINI_API_KEY is not configured.")

        system_parts = [m.content for m in messages if m.role == "system"]
        contents = [
            {
                "role": "model" if m.role == "assistant" else "user",
                "parts": [{"text": m.content}],
            }
            for m in messages
            if m.role != "system"
        ]

        payload: dict = {
            "contents": contents,
            "generationConfig": {"temperature": temperature},
        }
        if system_parts:
            payload["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}
        if tools:
            payload["tools"] = [
                {
                    "functionDeclarations": [
                        {
                            "name": t.name,
                            "description": t.description,
                            "parameters": t.parameters,
                        }
                        for t in tools
                    ]
                }
            ]

        url = f"{self.BASE_URL}/{self._model}:generateContent"
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                url,
                headers={"x-goog-api-key": self._api_key, "Content-Type": "application/json"},
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()

        candidates = data.get("candidates") or []
        parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
        text_chunks = [p["text"] for p in parts if "text" in p]
        tool_calls = [
            AIToolCall(
                name=p["functionCall"]["name"],
                arguments=p["functionCall"].get("args", {}),
            )
            for p in parts
            if "functionCall" in p
        ]

        usage_meta = data.get("usageMetadata") or {}
        usage = AIUsage(
            provider="gemini",
            model=self._model,
            prompt_tokens=int(usage_meta.get("promptTokenCount", 0)),
            completion_tokens=int(usage_meta.get("candidatesTokenCount", 0)),
            total_tokens=int(usage_meta.get("totalTokenCount", 0)),
        )
        return AIResponse(content="\n".join(text_chunks).strip(), usage=usage, tool_calls=tool_calls)
