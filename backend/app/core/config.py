from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    supabase_url: str = ""
    supabase_publishable_key: str = ""
    cors_origins: str = "http://localhost:5173"
    frontend_url: str = "http://localhost:5173"
    environment: str = "development"

    # Free-first AI provider configuration (kept strictly server-side)
    ai_provider: str = "none"  # "none" | "gemini" | "ollama"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"

    # Google OAuth 2.0 (Gmail & Calendar — kept strictly server-side)
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/v1/integrations/google/callback"
    oauth_state_secret: str = ""

    # M5 Expanded Integrations (GitHub & Official WhatsApp Business Cloud API)
    github_token: str = ""
    whatsapp_access_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_verify_token: str = ""

    # Smiley 2.0 Media Integrations (YouTube Data API v3 & Spotify Web API)
    youtube_api_key: str = ""
    spotify_client_id: str = ""
    spotify_client_secret: str = ""
    spotify_redirect_uri: str = "http://localhost:8000/api/v1/media/spotify/callback"

    @property
    def cors_origin_list(self) -> list[str]:
        # Browsers send Origin without a trailing slash, so "https://x.app/" would never match.
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip().rstrip("/")]


@lru_cache
def get_settings() -> Settings:
    return Settings()
