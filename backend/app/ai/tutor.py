"""Document chunking, RAG retrieval with citations, and Personal AI Tutor engine."""

import json
import re
from typing import Any
from supabase import Client

from app.ai.base import AIMessage, AIProvider, AIProviderNotConfiguredError
from app.ai.brain import _extract_json_object, _persist_usage

_HEADING_RE = re.compile(r"^(#{1,4}\s+.+)$", re.MULTILINE)
_PAGE_SLIDE_RE = re.compile(r"(\[(?:Page|Slide)\s+\d+\])", re.IGNORECASE)


def chunk_document_text(text: str, doc_name: str, chunk_size: int = 1200) -> list[dict[str, Any]]:
    """Split text into structured chunks preserving headings and page/slide markers."""
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
    chunks: list[dict[str, Any]] = []
    current_heading: str | None = None
    current_marker: str | None = None
    buf = ""
    idx = 0

    for para in paragraphs:
        h_match = _HEADING_RE.match(para)
        m_match = _PAGE_SLIDE_RE.search(para)

        if buf and (h_match or len(buf) + len(para) + 2 > chunk_size):
            chunks.append(
                {
                    "document_name": doc_name,
                    "chunk_index": idx,
                    "heading": current_heading,
                    "page_or_slide": current_marker,
                    "content": buf.strip(),
                }
            )
            idx += 1
            buf = para
        else:
            buf = f"{buf}\n\n{para}".strip() if buf else para

        if h_match:
            current_heading = h_match.group(1).lstrip("# ").strip()[:120]
        if m_match:
            current_marker = m_match.group(1)

    if buf:
        chunks.append(
            {
                "document_name": doc_name,
                "chunk_index": idx,
                "heading": current_heading,
                "page_or_slide": current_marker,
                "content": buf.strip(),
            }
        )
    return chunks


def search_drive_chunks(
    supabase: Client,
    query: str,
    *,
    document_ids: list[str] | None = None,
    limit: int = 6,
) -> list[dict[str, Any]]:
    q = supabase.table("drive_chunks").select("*").limit(80)
    rows = q.execute().data or []
    if document_ids:
        id_set = set(document_ids)
        rows = [r for r in rows if r.get("document_id") in id_set]

    terms = {t.strip(".,?!:;").lower() for t in query.split() if len(t.strip(".,?!:;")) > 2}
    if not terms:
        return rows[:limit]

    def _score(row: dict[str, Any]) -> int:
        hay = f"{row.get('document_name', '')} {row.get('heading', '')} {row.get('content', '')}".lower()
        return sum(1 for t in terms if t in hay)

    ranked = sorted(rows, key=_score, reverse=True)
    return ranked[:limit]


async def teach_unit_topic(
    *,
    provider: AIProvider,
    supabase: Client,
    user_id: str,
    unit: dict[str, Any],
    question: str | None = None,
) -> dict[str, Any]:
    if not provider.is_configured():
        raise AIProviderNotConfiguredError(provider.status().message)

    topics: list[str] = list(unit.get("topics") or [])
    idx = int(unit.get("current_topic_index") or 0)
    topic_title = topics[idx] if 0 <= idx < len(topics) else unit["title"]

    doc_ids = [str(d) for d in (unit.get("document_ids") or [])]
    chunks = search_drive_chunks(
        supabase,
        query=f"{unit['title']} {topic_title} {question or ''}",
        document_ids=doc_ids or None,
        limit=6,
    )
    citations = [
        {
            "document_name": c["document_name"],
            "heading": c.get("heading"),
            "page_or_slide": c.get("page_or_slide"),
        }
        for c in chunks
    ]

    context_text = "\n\n".join(
        f"[{c['document_name']} | {c.get('heading') or 'Section'} | {c.get('page_or_slide') or 'Chunk ' + str(c['chunk_index'])}]\n{c['content']}"
        for c in chunks
    )

    resp = await provider.generate(
        [
            AIMessage(
                role="system",
                content=(
                    "You are Smiley's Personal AI Tutor. Teach ONE topic at a time clearly: "
                    "(1) Foundational concept & explanation from the student's notes (cite document & section), "
                    "(2) Worked example, (3) Practical application, (4) One check-for-understanding question. "
                    "Explicitly distinguish [From Your Notes] vs [General Explanation]. Never fabricate citations."
                ),
            ),
            AIMessage(
                role="user",
                content=(
                    f"Unit: {unit['title']}\nTopic: {topic_title}\n"
                    f"Student question: {question or 'Teach this topic step by step.'}\n\n"
                    f"Reference Excerpts:\n{context_text or '(No indexed document chunks yet)'}"
                ),
            ),
        ],
        temperature=0.25,
    )
    _persist_usage(supabase, user_id, "tutor_lesson", resp.usage)

    session_rows = (
        supabase.table("tutor_sessions")
        .insert(
            {
                "user_id": user_id,
                "unit_id": unit["id"],
                "topic_title": topic_title,
                "lesson_content": resp.content,
                "citations": citations,
            }
        )
        .execute()
        .data
        or []
    )

    return {
        "session_id": session_rows[0]["id"] if session_rows else None,
        "topic_title": topic_title,
        "lesson": resp.content,
        "citations": citations,
    }


async def generate_cat_assessment(
    *,
    provider: AIProvider,
    supabase: Client,
    user_id: str,
    unit: dict[str, Any],
) -> dict[str, Any]:
    if not provider.is_configured():
        raise AIProviderNotConfiguredError(provider.status().message)

    doc_ids = [str(d) for d in (unit.get("document_ids") or [])]
    chunks = search_drive_chunks(supabase, query=unit["title"], document_ids=doc_ids or None, limit=6)
    context_text = "\n\n".join(f"[{c['document_name']}]\n{c['content']}" for c in chunks)

    resp = await provider.generate(
        [
            AIMessage(
                role="system",
                content=(
                    "Generate 3 CAT-style university assessment questions based on the provided notes. "
                    'Return ONLY JSON: {"questions": [{"question": "...", "expected_points": "..."}]}'
                ),
            ),
            AIMessage(role="user", content=f"Unit: {unit['title']}\n\nNotes:\n{context_text}"),
        ],
        temperature=0.2,
    )
    _persist_usage(supabase, user_id, "tutor_quiz", resp.usage)
    parsed = _extract_json_object(resp.content)
    questions = parsed.get("questions") or []
    return {"unit_title": unit["title"], "questions": questions}
