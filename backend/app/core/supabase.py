from supabase import Client, create_client

from app.core.config import Settings


def get_supabase_client(settings: Settings) -> Client:
    """Create a Supabase client using the project URL and publishable/anon key."""
    if not settings.supabase_url or not settings.supabase_publishable_key:
        raise RuntimeError("SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY must be configured.")
    return create_client(settings.supabase_url, settings.supabase_publishable_key)


def get_user_supabase_client(settings: Settings, access_token: str) -> Client:
    """Create a Supabase client scoped to the authenticated user's JWT for RLS."""
    client = get_supabase_client(settings)
    client.postgrest.auth(access_token)
    return client
