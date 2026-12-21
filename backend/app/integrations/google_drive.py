"""Google Drive v3 REST API helpers (listing, exporting, reading, and creating docs)."""

import io
import re
from typing import Any
import xml.etree.ElementTree as ET
import zipfile
import httpx

from app.integrations.google_api import GoogleAPIError, _extract_google_error

DRIVE_BASE = "https://www.googleapis.com/drive/v3/files"

GOOGLE_EXPORT_MIME: dict[str, str] = {
    "application/vnd.google-apps.document": "text/plain",
    "application/vnd.google-apps.spreadsheet": "text/csv",
    "application/vnd.google-apps.presentation": "text/plain",
}


async def list_drive_files(
    access_token: str,
    *,
    query: str | None = None,
    page_size: int = 25,
) -> list[dict[str, Any]]:
    q_parts = ["trashed = false"]
    if query and query.strip():
        safe_q = query.strip().replace("'", "\\'")
        q_parts.append(f"name contains '{safe_q}'")

    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.get(
            DRIVE_BASE,
            headers={"Authorization": f"Bearer {access_token}"},
            params={
                "q": " and ".join(q_parts),
                "pageSize": page_size,
                "fields": "files(id,name,mimeType,modifiedTime,webViewLink,parents)",
                "orderBy": "modifiedTime desc",
            },
        )
        if resp.status_code >= 400:
            raise GoogleAPIError(resp.status_code, _extract_google_error(resp))
        return resp.json().get("files") or []


def _extract_docx_bytes(raw: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        xml_data = zf.read("word/document.xml")
    root = ET.fromstring(xml_data)
    texts = [el.text for el in root.iter() if el.text and el.tag.endswith("}t")]
    return re.sub(r"\s+", " ", " ".join(texts)).strip()


def _extract_pptx_bytes(raw: bytes) -> str:
    slides: list[str] = []
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        slide_names = sorted(
            n for n in zf.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")
        )
        for idx, sname in enumerate(slide_names, start=1):
            root = ET.fromstring(zf.read(sname))
            texts = [el.text for el in root.iter() if el.text and el.tag.endswith("}t")]
            if texts:
                slides.append(f"[Slide {idx}] " + " ".join(texts))
    return "\n".join(slides).strip()


async def download_drive_file_text(
    access_token: str,
    *,
    file_id: str,
    mime_type: str,
) -> str:
    """Download or export a Drive file and extract structured text."""
    headers = {"Authorization": f"Bearer {access_token}"}
    async with httpx.AsyncClient(timeout=30.0) as client:
        if mime_type in GOOGLE_EXPORT_MIME:
            export_mime = GOOGLE_EXPORT_MIME[mime_type]
            resp = await client.get(
                f"{DRIVE_BASE}/{file_id}/export",
                headers=headers,
                params={"mimeType": export_mime},
            )
            if resp.status_code >= 400:
                raise GoogleAPIError(resp.status_code, _extract_google_error(resp))
            return resp.text[:40000]

        resp = await client.get(
            f"{DRIVE_BASE}/{file_id}",
            headers=headers,
            params={"alt": "media"},
        )
        if resp.status_code >= 400:
            raise GoogleAPIError(resp.status_code, _extract_google_error(resp))

        raw = resp.content
        if mime_type in ("text/plain", "text/markdown", "text/csv", "application/json"):
            return raw.decode("utf-8", errors="replace")[:40000]
        if "wordprocessingml" in mime_type:
            return _extract_docx_bytes(raw)[:40000]
        if "presentationml" in mime_type:
            return _extract_pptx_bytes(raw)[:40000]
        # Fallback UTF-8 printable text extraction for PDF/other binary formats
        decoded = raw.decode("utf-8", errors="ignore")
        return re.sub(r"[^\x20-\x7E\n\r\t]+", " ", decoded).strip()[:40000]


async def create_drive_text_file(
    *,
    access_token: str,
    title: str,
    content: str,
) -> dict[str, Any]:
    """Create a Google Doc in Drive using multipart upload. Only for approved actions."""
    boundary = "smiley_drive_boundary_001"
    metadata = f'{{"name": "{title.replace(chr(34), "")}", "mimeType": "application/vnd.google-apps.document"}}'
    body = (
        f"--{boundary}\r\n"
        "Content-Type: application/json; charset=UTF-8\r\n\r\n"
        f"{metadata}\r\n"
        f"--{boundary}\r\n"
        "Content-Type: text/plain; charset=UTF-8\r\n\r\n"
        f"{content}\r\n"
        f"--{boundary}--"
    )
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post(
            "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": f"multipart/related; boundary={boundary}",
            },
            content=body.encode("utf-8"),
        )
        if resp.status_code >= 400:
            raise GoogleAPIError(resp.status_code, _extract_google_error(resp))
        return resp.json()
