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
    folder_id: str | None = None,
    page_size: int = 40,
) -> list[dict[str, Any]]:
    q_parts = ["trashed = false"]
    if folder_id and folder_id.strip():
        safe_fid = folder_id.strip().replace("'", "\\'")
        q_parts.append(f"'{safe_fid}' in parents")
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
                "orderBy": "folder,modifiedTime desc",
            },
        )
        if resp.status_code >= 400:
            raise GoogleAPIError(resp.status_code, _extract_google_error(resp))
        return resp.json().get("files") or []


def _extract_pdf_bytes(raw: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(raw))
    pages: list[str] = []
    for idx, page in enumerate(reader.pages, start=1):
        txt = (page.extract_text() or "").strip()
        if txt:
            pages.append(f"[Page {idx}]\n{txt}")
    return "\n\n".join(pages).strip()


def _extract_xlsx_bytes(raw: bytes) -> str:
    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    sheets: list[str] = []
    for name in wb.sheetnames:
        ws = wb[name]
        rows_out: list[str] = []
        for r_idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
            vals = [str(v) if v is not None else "" for v in row]
            if any(vals):
                rows_out.append(f"Row {r_idx}: " + " | ".join(vals))
            if r_idx >= 200:
                break
        if rows_out:
            sheets.append(f"[Sheet: {name}]\n" + "\n".join(rows_out))
    wb.close()
    return "\n\n".join(sheets).strip()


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
        if mime_type == "application/pdf":
            return _extract_pdf_bytes(raw)[:40000]
        if "spreadsheetml" in mime_type:
            return _extract_xlsx_bytes(raw)[:40000]
        if "wordprocessingml" in mime_type:
            return _extract_docx_bytes(raw)[:40000]
        if "presentationml" in mime_type:
            return _extract_pptx_bytes(raw)[:40000]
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
