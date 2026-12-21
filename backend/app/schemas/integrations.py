from datetime import datetime
from pydantic import BaseModel, Field


class GoogleAccountOut(BaseModel):
    id: str
    provider: str = "google"
    account_email: str | None = None
    account_label: str | None = None
    services: list[str] = []
    scopes: list[str] = []
    status: str
    connected: bool
    last_synced_at: datetime | None = None
    gmail_history_id: str | None = None
    sync_error: str | None = None


class GoogleStatusOut(BaseModel):
    oauth_configured: bool
    connected: bool
    status: str
    account_email: str | None = None
    scopes: list[str] = []
    last_synced_at: datetime | None = None
    gmail_history_id: str | None = None
    sync_error: str | None = None
    accounts_count: int = 0
    accounts: list[GoogleAccountOut] = []


class GoogleAuthUrlOut(BaseModel):
    url: str


class GoogleExchangeRequest(BaseModel):
    code: str
    state: str
    account_label: str | None = Field(default=None, max_length=60)
