import hashlib
import json
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.ai.base import AIProviderNotConfiguredError
from app.ai.factory import get_ai_provider
from app.ai.tutor import chunk_document_text, generate_cat_assessment, teach_unit_topic
from app.core.audit import record_activity
from app.core.auth import AuthenticatedUser, get_current_user
from app.core.config import Settings, get_settings
from app.integrations.google_api import GoogleAPIError, GoogleAuthError, get_valid_google_access_token
from app.integrations.google_drive import download_drive_file_text, list_drive_files

router = APIRouter(prefix="/api/v1", tags=["drive-and-tutor"])


class IndexDriveFileRequest(BaseModel):
    integration_id: str | None = None
    external_file_id: str
    name: str
    mime_type: str
    web_view_link: str | None = None
    modified_time: str | None = None


class ProposeDriveDocRequest(BaseModel):
    integration_id: str | None = None
    title: str = Field(..., min_length=1, max_length=200)
    content: str = Field(..., min_length=1, max_length=20000)


class TutorUnitCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: str | None = None
    document_ids: list[str] = Field(default_factory=list)
    topics: list[str] = Field(default_factory=list)


class TutorTeachRequest(BaseModel):
    question: str | None = None
    advance_topic: bool = False


class IndexDriveFolderRequest(BaseModel):
    integration_id: str | None = None
    folder_id: str


@router.get("/drive/files")
async def browse_drive_files(
    integration_id: str | None = Query(default=None),
    q: str | None = Query(default=None),
    folder_id: str | None = Query(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> list[dict[str, Any]]:
    try:
        token = await get_valid_google_access_token(
            current_user.supabase, settings, integration_id=integration_id
        )
        return await list_drive_files(token, query=q, folder_id=folder_id)
    except GoogleAuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except GoogleAPIError as exc:
        raise HTTPException(status_code=502, detail=f"Google Drive API error: {exc}") from exc


@router.post("/drive/index-folder")
async def index_drive_folder(
    body: IndexDriveFolderRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    try:
        token = await get_valid_google_access_token(
            current_user.supabase, settings, integration_id=body.integration_id
        )
        files = await list_drive_files(token, folder_id=body.folder_id, page_size=50)
    except GoogleAuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except GoogleAPIError as exc:
        raise HTTPException(status_code=502, detail=f"Google Drive API error: {exc}") from exc

    indexed: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    seen_ids: set[str] = set()

    for f in files:
        if f.get("mimeType") == "application/vnd.google-apps.folder":
            continue
        fid = str(f["id"])
        seen_ids.add(fid)
        try:
            res = await index_drive_file(
                IndexDriveFileRequest(
                    integration_id=body.integration_id,
                    external_file_id=fid,
                    name=str(f.get("name") or fid),
                    mime_type=str(f.get("mimeType") or "application/octet-stream"),
                    web_view_link=f.get("webViewLink"),
                    modified_time=f.get("modifiedTime"),
                ),
                current_user=current_user,
                settings=settings,
            )
            indexed.append({"file_id": fid, "name": f.get("name"), **res})
        except Exception as exc:
            errors.append({"file_id": fid, "name": str(f.get("name") or fid), "error": str(exc)})

    return {
        "folder_id": body.folder_id,
        "total_files": len(seen_ids),
        "indexed_count": len(indexed),
        "error_count": len(errors),
        "results": indexed,
        "errors": errors,
    }


@router.post("/drive/index")
async def index_drive_file(
    body: IndexDriveFileRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    existing = (
        current_user.supabase.table("drive_documents")
        .select("*")
        .eq("external_file_id", body.external_file_id)
        .execute()
        .data
        or []
    )
    if existing and body.modified_time and existing[0].get("modified_time") == body.modified_time:
        return {"document_id": existing[0]["id"], "status": "unchanged", "chunks_count": 0}

    try:
        token = await get_valid_google_access_token(
            current_user.supabase, settings, integration_id=body.integration_id
        )
        text = await download_drive_file_text(
            token, file_id=body.external_file_id, mime_type=body.mime_type
        )
    except GoogleAuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except GoogleAPIError as exc:
        raise HTTPException(status_code=502, detail=f"Drive download error: {exc}") from exc

    content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
    doc_payload = {
        "user_id": current_user.id,
        "integration_id": body.integration_id,
        "external_file_id": body.external_file_id,
        "name": body.name,
        "mime_type": body.mime_type,
        "web_view_link": body.web_view_link,
        "modified_time": body.modified_time,
        "content_hash": content_hash,
    }
    if existing:
        doc_id = existing[0]["id"]
        current_user.supabase.table("drive_documents").update(doc_payload).eq("id", doc_id).execute()
        current_user.supabase.table("drive_chunks").delete().eq("document_id", doc_id).execute()
    else:
        ins = current_user.supabase.table("drive_documents").insert(doc_payload).execute().data or []
        doc_id = ins[0]["id"]

    chunks = chunk_document_text(text, body.name)
    for ch in chunks:
        current_user.supabase.table("drive_chunks").insert(
            {"user_id": current_user.id, "document_id": doc_id, **ch}
        ).execute()

    record_activity(
        current_user.supabase,
        user_id=current_user.id,
        entity_type="drive_document",
        entity_id=doc_id,
        action="drive.indexed",
        details={"name": body.name, "chunks_count": len(chunks)},
    )
    return {"document_id": doc_id, "status": "indexed", "chunks_count": len(chunks)}


@router.get("/drive/documents")
def list_indexed_documents(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> list[dict[str, Any]]:
    return (
        current_user.supabase.table("drive_documents")
        .select("*")
        .order("last_indexed_at", desc=True)
        .execute()
        .data
        or []
    )


@router.delete("/drive/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_indexed_document(
    document_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> None:
    res = current_user.supabase.table("drive_documents").delete().eq("id", document_id).execute()
    if not (res.data or []):
        raise HTTPException(status_code=404, detail="Indexed document not found.")


@router.post("/drive/propose-create")
def propose_drive_document_creation(
    body: ProposeDriveDocRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, str]:
    payload = body.model_dump(exclude_none=True)
    payload_hash = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    rows = (
        current_user.supabase.table("approvals")
        .insert(
            {
                "user_id": current_user.id,
                "action_type": "create_drive_doc",
                "title": f"Save study document to Drive: {body.title}",
                "description": f"Create Google Doc '{body.title}' ({len(body.content)} chars)",
                "payload": payload,
                "payload_hash": payload_hash,
                "requested_by": "smiley",
            }
        )
        .execute()
        .data
        or []
    )
    return {"approval_id": rows[0]["id"], "status": "pending"}


@router.get("/tutor/units")
def list_tutor_units(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> list[dict[str, Any]]:
    return (
        current_user.supabase.table("tutor_units")
        .select("*")
        .order("created_at", desc=True)
        .execute()
        .data
        or []
    )


@router.post("/tutor/units", status_code=status.HTTP_201_CREATED)
def create_tutor_unit(
    body: TutorUnitCreate,
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    rows = (
        current_user.supabase.table("tutor_units")
        .insert(
            {
                "user_id": current_user.id,
                "title": body.title.strip(),
                "description": body.description,
                "document_ids": body.document_ids,
                "topics": body.topics or [body.title.strip()],
                "current_topic_index": 0,
            }
        )
        .execute()
        .data
        or []
    )
    return rows[0]


@router.post("/tutor/units/{unit_id}/teach")
async def teach_next_lesson(
    unit_id: str,
    body: TutorTeachRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    units = current_user.supabase.table("tutor_units").select("*").eq("id", unit_id).execute().data or []
    if not units:
        raise HTTPException(status_code=404, detail="Tutor unit not found.")
    unit = units[0]

    if body.advance_topic:
        topics = unit.get("topics") or []
        next_idx = min(int(unit.get("current_topic_index") or 0) + 1, max(0, len(topics) - 1))
        current_user.supabase.table("tutor_units").update({"current_topic_index": next_idx}).eq(
            "id", unit_id
        ).execute()
        unit["current_topic_index"] = next_idx

    provider = get_ai_provider(settings)
    try:
        return await teach_unit_topic(
            provider=provider,
            supabase=current_user.supabase,
            user_id=current_user.id,
            unit=unit,
            question=body.question,
        )
    except AIProviderNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/tutor/units/{unit_id}/quiz")
async def generate_unit_quiz(
    unit_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    units = current_user.supabase.table("tutor_units").select("*").eq("id", unit_id).execute().data or []
    if not units:
        raise HTTPException(status_code=404, detail="Tutor unit not found.")
    provider = get_ai_provider(settings)
    try:
        return await generate_cat_assessment(
            provider=provider,
            supabase=current_user.supabase,
            user_id=current_user.id,
            unit=units[0],
        )
    except AIProviderNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
