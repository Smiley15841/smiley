from typing import Any
from supabase import Client


def record_activity(
    supabase: Client,
    *,
    user_id: str,
    entity_type: str,
    action: str,
    entity_id: str | None = None,
    actor: str = "user",
    details: dict[str, Any] | None = None,
) -> None:
    """Append an entry to the user's RLS-protected activity_logs table."""
    payload: dict[str, Any] = {
        "user_id": user_id,
        "entity_type": entity_type,
        "action": action,
        "actor": actor,
        "details": details or {},
    }
    if entity_id is not None:
        payload["entity_id"] = entity_id
    supabase.table("activity_logs").insert(payload).execute()
