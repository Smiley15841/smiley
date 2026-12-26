"""YouTube Data API v3 & Spotify Web API helpers for Smiley 2.0 Media & Learning."""

from typing import Any
import httpx


class MediaIntegrationError(RuntimeError):
    """Raised when a media provider is unconfigured or returns an API error."""


async def search_youtube_videos(
    *,
    api_key: str,
    query: str,
    max_results: int = 5,
) -> list[dict[str, Any]]:
    if not api_key.strip():
        raise MediaIntegrationError("YOUTUBE_API_KEY is not configured in backend/.env.")

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(
            "https://www.googleapis.com/youtube/v3/search",
            params={
                "part": "snippet",
                "q": query.strip(),
                "type": "video",
                "maxResults": min(max(max_results, 1), 10),
                "relevanceLanguage": "en",
                "key": api_key.strip(),
            },
        )
        if resp.status_code >= 400:
            raise MediaIntegrationError(f"YouTube API HTTP {resp.status_code}: {resp.text[:200]}")
        items = resp.json().get("items") or []

    return [
        {
            "video_id": it["id"]["videoId"],
            "title": it["snippet"]["title"],
            "channel": it["snippet"]["channelTitle"],
            "description": it["snippet"].get("description", "")[:240],
            "published_at": it["snippet"].get("publishedAt"),
            "url": f"https://www.youtube.com/watch?v={it['id']['videoId']}",
            "thumbnail": (it["snippet"].get("thumbnails") or {}).get("medium", {}).get("url"),
        }
        for it in items
        if (it.get("id") or {}).get("videoId")
    ]


async def search_spotify_catalog(
    *,
    client_id: str,
    client_secret: str,
    query: str,
    search_type: str = "track",
    limit: int = 5,
) -> list[dict[str, Any]]:
    if not client_id.strip() or not client_secret.strip():
        raise MediaIntegrationError(
            "SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET are not configured in backend/.env."
        )

    async with httpx.AsyncClient(timeout=15.0) as client:
        tok_resp = await client.post(
            "https://accounts.spotify.com/api/token",
            data={"grant_type": "client_credentials"},
            auth=(client_id.strip(), client_secret.strip()),
        )
        if tok_resp.status_code >= 400:
            raise MediaIntegrationError(f"Spotify auth HTTP {tok_resp.status_code}")
        token = tok_resp.json()["access_token"]

        s_resp = await client.get(
            "https://api.spotify.com/v1/search",
            headers={"Authorization": f"Bearer {token}"},
            params={"q": query.strip(), "type": search_type, "limit": min(max(limit, 1), 10)},
        )
        if s_resp.status_code >= 400:
            raise MediaIntegrationError(f"Spotify search HTTP {s_resp.status_code}")
        data = s_resp.json()

    tracks = ((data.get("tracks") or {}).get("items")) or []
    return [
        {
            "id": t["id"],
            "name": t["name"],
            "artists": ", ".join(a["name"] for a in (t.get("artists") or [])),
            "album": (t.get("album") or {}).get("name"),
            "url": (t.get("external_urls") or {}).get("spotify"),
        }
        for t in tracks
    ]
