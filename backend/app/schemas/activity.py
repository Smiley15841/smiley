from datetime import datetime
from typing import Any
from pydantic import BaseModel


class ActivityLogOut(BaseModel):
    id: str
    user_id: str
    entity_type: str
    entity_id: str | None = None
    action: str
    actor: str
    details: dict[str, Any]
    created_at: datetime
