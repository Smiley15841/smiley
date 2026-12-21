"""Persistent memory, RAG retrieval contracts, and privacy redaction helpers."""

from dataclasses import dataclass, field
import re
from typing import Protocol


@dataclass(frozen=True)
class MemoryRecord:
    id: str
    user_id: str
    source_type: str  # "project" | "task" | "commitment" | "daily_log" | "note"
    source_id: str | None
    content: str
    metadata: dict = field(default_factory=dict)


class MemoryRetriever(Protocol):
    """Contract for Supabase-backed RAG retrieval (implemented in M2)."""

    def retrieve(self, user_id: str, query: str, limit: int = 8) -> list[MemoryRecord]:
        """Retrieve relevant personal and project context for the authenticated user."""


_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?:\+?\d[\d\s\-().]{7,}\d)")


def sanitize_for_external_provider(text: str, redact_pii: bool = True) -> str:
    """Redact common PII patterns before sending context to a cloud AI provider."""
    if not redact_pii or not text:
        return text
    redacted = _EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    redacted = _PHONE_RE.sub("[REDACTED_PHONE]", redacted)
    return redacted
