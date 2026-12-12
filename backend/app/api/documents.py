"""Document endpoints (Phase 7.3).

Org scoping on every endpoint via `CurrentUser` (Phase 7.6). File text is
NEVER logged (R-3). Filenames sanitized; storage paths server-controlled
(Phase 7.5).
"""
from __future__ import annotations

import contextlib
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser, DbSession, require_role
from app.core.storage import StorageError, get_storage, sanitize_filename
from app.models.document import Document
from app.models.user import UserRole
from app.pipeline.graph import ACTIVE_EXTRACTION_STATUSES, run_extraction
from app.pipeline.parse import NoTextLayerError
from app.schemas.document import (
    MAX_UPLOAD_BYTES,
    SUPPORTED_MIME,
    DocumentResponse,
    DocumentTextResponse,
    ExtractionStatusResponse,
)
from app.services.audit import log_action

router = APIRouter(prefix="/documents", tags=["documents"])


def _storage_key(org_id: uuid.UUID, document_id: uuid.UUID, version: int, filename: str) -> str:
    """`{org_id}/{document_id}/v{version}/{filename}` (Phase 7.5)."""
    return f"{org_id}/{document_id}/v{version}/{filename}"


def _load_document_or_404(
    db: Session, document_id: uuid.UUID, user: CurrentUser
) -> Document:
    """Access check (Phase 7.6): 404 — never leak existence across orgs."""
    doc = db.get(Document, document_id)
    if doc is None or doc.organization_id != user.organization_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return doc


@router.post("", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    user: CurrentUser,
    db: DbSession,
    file: UploadFile = File(...),  # noqa: B008 — FastAPI DI pattern
    replaces_document_id: uuid.UUID | None = None,
) -> DocumentResponse:
    """Upload PDF/DOCX; create Document row (version=1, or +1 on re-upload).

    Version handling (Phase 7.4 / US-8): passing `replaces_document_id`
    creates a new Document with version+1 linked via `parent_document_id`.
    """
    if file.content_type not in SUPPORTED_MIME:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Unsupported file type")

    # UploadFile gives a spooled file; read with the size cap enforced.
    data = await file.read()
    if len(data) == 0:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Empty file")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="File too large")

    # Re-upload / versioning
    version = 1
    if replaces_document_id is not None:
        prior = _load_document_or_404(db, replaces_document_id, user)
        version = prior.version + 1

    doc = Document(
        id=uuid.uuid4(),  # explicit so the storage key can embed it pre-insert
        organization_id=user.organization_id,
        uploaded_by=user.id,
        filename=sanitize_filename(file.filename or "document", fallback="document"),
        mime_type=file.content_type or "application/octet-stream",
        version=version,
        parent_document_id=replaces_document_id,
    )

    storage = get_storage()
    try:
        doc.storage_path = storage.save(data, _storage_key(user.organization_id, doc.id, version, doc.filename))
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Storage failure") from exc

    db.add(doc)
    db.flush()
    log_action(
        db,
        organization_id=user.organization_id,
        actor_id=user.id,
        entity_type="document",
        entity_id=doc.id,
        action="document.uploaded",
        details={
            "filename": doc.filename,
            "mime_type": doc.mime_type,
            "version": doc.version,
            "replaces_document_id": str(replaces_document_id) if replaces_document_id else None,
        },
    )
    return DocumentResponse.model_validate(doc)


@router.get("", response_model=list[DocumentResponse])
def list_documents(user: CurrentUser, db: DbSession) -> list[DocumentResponse]:
    """List the org's documents (newest first)."""
    rows = db.scalars(
        select(Document)
        .where(Document.organization_id == user.organization_id)
        .order_by(Document.uploaded_at.desc())
    ).all()
    return [DocumentResponse.model_validate(r) for r in rows]


@router.get("/{document_id}", response_model=DocumentResponse)
def get_document(document_id: uuid.UUID, user: CurrentUser, db: DbSession) -> DocumentResponse:
    return DocumentResponse.model_validate(_load_document_or_404(db, document_id, user))


@router.get("/{document_id}/content")
def download_document(document_id: uuid.UUID, user: CurrentUser, db: DbSession) -> dict[str, str]:
    """Return the stored file bytes (base64 in JSON for v1; streaming later)."""
    import base64

    doc = _load_document_or_404(db, document_id, user)
    try:
        data = get_storage().read(doc.storage_path)
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File missing from storage") from exc
    return {
        "filename": doc.filename,
        "mime_type": doc.mime_type,
        "content_base64": base64.b64encode(data).decode("ascii"),
    }


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
) -> None:
    """Admin or uploader deletes; hard delete cascades clauses/obligations.

    Decision (Phase 7.3): hard delete with CASCADE + audit log entry; block
    delete is deferred — obligations keep their copied citation fields
    (Obligation.citation_page/offsets) but lose the FK via SET NULL on
    extracted_clause_id. Only admin or uploader may delete.
    """
    doc = _load_document_or_404(db, document_id, user)
    if not (user.role == UserRole.ADMIN or doc.uploaded_by == user.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")

    # Best-effort storage cleanup; DB row deletion is the source of truth.
    with contextlib.suppress(StorageError):
        get_storage().delete(doc.storage_path)

    log_action(
        db,
        organization_id=user.organization_id,
        actor_id=user.id,
        entity_type="document",
        entity_id=doc.id,
        action="document.deleted",
        details={"filename": doc.filename, "version": doc.version},
    )
    db.delete(doc)


@router.get("/{document_id}/text", response_model=DocumentTextResponse)
def get_document_text(document_id: uuid.UUID, user: CurrentUser, db: DbSession) -> DocumentTextResponse:
    """Full extracted text (Phase 17.4): the DOCX text view (and PDF fallback)
    renders this with inline highlights — the citation offsets point into
    exactly this string (see `parse.extract_full_text`).

    Parsing is deterministic, so offsets are stable across calls; no LLM.
    """
    from app.pipeline.parse import extract_full_text, parse_docx, parse_pdf

    doc = _load_document_or_404(db, document_id, user)
    try:
        data = get_storage().read(doc.storage_path)
        if doc.mime_type.endswith("pdf"):
            chunks = parse_pdf(data)
        elif "wordprocessingml" in doc.mime_type:
            chunks = parse_docx(data)
        else:
            raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Unsupported file type")
    except NoTextLayerError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return DocumentTextResponse(
        filename=doc.filename,
        mime_type=doc.mime_type,
        text=extract_full_text(chunks),
    )


@router.post(
    "/{document_id}/extract",
    response_model=ExtractionStatusResponse,
    status_code=status.HTTP_202_ACCEPTED,
    # Re-runs delete reviewed clauses and call the paid LLM (Phase 12.4);
    # keep that destructive/costly action admin-only like task edits.
    dependencies=[Depends(require_role(UserRole.ADMIN))],
)
def trigger_extraction(
    document_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    user: CurrentUser,
    db: DbSession,
) -> ExtractionStatusResponse:
    """Enqueue the LangGraph pipeline (Phase 12.2) as a background task.

    Concurrency guard (Phase 12.5): 409 with the current status if a run is
    already active. Re-runs on completed/failed docs reset previous clauses
    (Phase 12.4, handled inside `run_extraction`).
    """
    doc = _load_document_or_404(db, document_id, user)
    if doc.extraction_status in ACTIVE_EXTRACTION_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"message": "Extraction already running", "current_status": doc.extraction_status},
        )
    doc.extraction_status = "queued"
    doc.extraction_error = None
    # Commit NOW: FastAPI dependency teardown (get_db) runs *after* background
    # tasks, so a teardown-commit would clobber the task's terminal status.
    db.commit()
    background_tasks.add_task(run_extraction, doc.id)
    return ExtractionStatusResponse(status="queued")


@router.get("/{document_id}/status", response_model=ExtractionStatusResponse)
def extraction_status(document_id: uuid.UUID, user: CurrentUser, db: DbSession) -> ExtractionStatusResponse:
    """Live extraction job status from the Document row (Phase 12.3)."""
    doc = _load_document_or_404(db, document_id, user)
    progress = {"done": doc.extraction_progress_done, "total": doc.extraction_progress_total}
    return ExtractionStatusResponse(
        status=doc.extraction_status,
        progress=progress,
        error=doc.extraction_error,
    )
