"""Abstract AI provider interface and shared data structures."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


class AIProviderNotConfiguredError(RuntimeError):
    """Raised when an AI call is attempted without a configured provider."""


@dataclass(frozen=True)
class AIMessage:
    role: str  # "system" | "user" | "assistant" | "tool"
    content: str


@dataclass(frozen=True)
class AIToolDefinition:
    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class AIToolCall:
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class AIUsage:
    provider: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


@dataclass(frozen=True)
class AIResponse:
    content: str
    usage: AIUsage
    tool_calls: list[AIToolCall] = field(default_factory=list)


@dataclass(frozen=True)
class AIProviderStatus:
    provider: str
    model: str
    configured: bool
    is_local: bool
    free_tier_only: bool
    message: str


class AIProvider(ABC):
    """Provider-agnostic interface for cloud free-tier, local, or future paid LLMs."""

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True only when required credentials/endpoints are explicitly configured."""

    @abstractmethod
    def status(self) -> AIProviderStatus:
        """Return honest configuration status without making external API calls."""

    @abstractmethod
    async def generate(
        self,
        messages: list[AIMessage],
        tools: list[AIToolDefinition] | None = None,
        temperature: float = 0.2,
    ) -> AIResponse:
        """Generate a response. Must raise AIProviderNotConfiguredError if unconfigured."""
