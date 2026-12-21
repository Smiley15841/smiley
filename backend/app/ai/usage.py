"""Token usage and AI request tracking structures."""

from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.ai.base import AIUsage


@dataclass(frozen=True)
class UsageRecord:
    user_id: str
    feature: str
    provider: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    recorded_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class TokenUsageTracker:
    """In-memory request usage accumulator (persisted to Supabase in M2)."""

    def __init__(self) -> None:
        self._records: list[UsageRecord] = []

    def record(self, user_id: str, feature: str, usage: AIUsage) -> UsageRecord:
        entry = UsageRecord(
            user_id=user_id,
            feature=feature,
            provider=usage.provider,
            model=usage.model,
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
            total_tokens=usage.total_tokens,
        )
        self._records.append(entry)
        return entry

    def summary(self) -> dict[str, int]:
        return {
            "requests": len(self._records),
            "prompt_tokens": sum(r.prompt_tokens for r in self._records),
            "completion_tokens": sum(r.completion_tokens for r in self._records),
            "total_tokens": sum(r.total_tokens for r in self._records),
        }
