"""Evidence attachments API (Phase 22).

Access model:
- Any org member may upload evidence to a task (FR-5.1: members "attach
  evidence"); the task is resolved through its org, never from the request.
- Listing/downloading is org-scoped (404 across orgs).
- Deleting is limited to the uploader or an admin (Phase 22.3).
- Files are stored under `{org_id}/evidence/{task_id}/{attachment_id}/{name}`
  (Phase 22.5) via the storage abstraction; client filenames are sanitized
  and never used as paths directly.
"""
from __future__ import annotations

import base64
import contextlib
import uuid

from fastapi import APIRouter, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser, DbSession
from app.core.storage import StorageError, get_storage, sanitize_filename
from app.models.evidence_attachment import EvidenceAttachment
from app.models.task import Task
from app.models.user import User, UserRole
from app.schemas.evidence import (
    MAX_EVIDENCE_BYTES,
    SUPPORTED_EVIDENCE_MIME,
    EvidenceContentResponse,
    EvidenceResponse,
)
from app.services.audit import log_action

router = APIRouter(tags=["evidence"])


def _load_task_or_404(db: Session, task_id: uuid.UUID, user: CurrentUser) -> Task:
    """Org-scoped task lookup: 404 — never leak existence across orgs."""
    task = db.get(Task, task_id)
    if task is None or task.organization_id != user.organization_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    return task


def _load_evidence_or_404(
    db: Session, evidence_id: uuid.UUID, user: CurrentUser
) -> tuple[EvidenceAttachment, Task]:
    evidence = db.get(EvidenceAttachment, evidence_id)
    if evidence is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence not found")
    task = _load_task_or_404(db, evidence.task_id, user)
    return evidence, task


def _storage_key(organization_id: uuid.UUID, task_id: uuid.UUID, evidence_id: uuid.UUID, filename: str) -> str:
    """`{org_id}/evidence/{task_id}/{attachment_id}/{filename}` (Phase 22.5)."""
    return f"{organization_id}/evidence/{task_id}/{evidence_id}/{filename}"


def _to_response(db: Session, evidence: EvidenceAttachment) -> EvidenceResponse:
    email = db.scalar(select(User.email).where(User.id == evidence.uploaded_by))
    return EvidenceResponse(
        id=evidence.id,
        task_id=evidence.task_id,
        filename=evidence.filename,
        mime_type=evidence.mime_type,
        size_bytes=evidence.size_bytes,
        uploaded_by=evidence.uploaded_by,
        uploaded_by_email=email or "unknown",
        uploaded_at=evidence.uploaded_at,
    )


@router.post(
    "/tasks/{task_id}/evidence",
    response_model=EvidenceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_evidence(
    task_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    file: UploadFile = File(...),  # noqa: B008 — FastAPI DI pattern
) -> EvidenceResponse:
    """Attach one file to a task (members included, FR-5.1)."""
    task = _load_task_or_404(db, task_id, user)

    if file.content_type not in SUPPORTED_EVIDENCE_MIME:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Unsupported file type"
        )

    data = await file.read()
    if len(data) == 0:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Empty file")
    if len(data) > MAX_EVIDENCE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="File too large"
        )

    evidence = EvidenceAttachment(
        id=uuid.uuid4(),  # explicit so the storage key can embed it pre-insert
        task_id=task.id,
        filename=sanitize_filename(file.filename or "evidence"),
        mime_type=file.content_type or "application/octet-stream",
        size_bytes=len(data),
        uploaded_by=user.id,
    )
    try:
        evidence.storage_path = get_storage().save(
            data,
            _storage_key(user.organization_id, task.id, evidence.id, evidence.filename),
        )
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Storage failure"
        ) from exc

    db.add(evidence)
    db.flush()

    log_action(
        db,
        organization_id=user.organization_id,
        actor_id=user.id,
        entity_type="evidence_attachment",
        entity_id=evidence.id,
        action="evidence.uploaded",
        details={
            "task_id": str(task.id),
            "filename": evidence.filename,
            "size_bytes": evidence.size_bytes,
        },
    )
    return _to_response(db, evidence)


@router.get("/tasks/{task_id}/evidence", response_model=list[EvidenceResponse])
def list_evidence(task_id: uuid.UUID, user: CurrentUser, db: DbSession) -> list[EvidenceResponse]:
    """Newest first; any org member may view a task's evidence."""
    task = _load_task_or_404(db, task_id, user)
    rows = db.scalars(
        select(EvidenceAttachment)
        .where(EvidenceAttachment.task_id == task.id)
        .order_by(EvidenceAttachment.uploaded_at.desc())
    ).all()
    return [_to_response(db, evidence) for evidence in rows]


@router.get("/evidence/{evidence_id}", response_model=EvidenceContentResponse)
def download_evidence(
    evidence_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> EvidenceContentResponse:
    """Download bytes (base64 JSON, consistent with document content)."""
    evidence, _task = _load_evidence_or_404(db, evidence_id, user)
    try:
        data = get_storage().read(evidence.storage_path)
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="File missing from storage"
        ) from exc
    return EvidenceContentResponse(
        filename=evidence.filename,
        mime_type=evidence.mime_type,
        size_bytes=evidence.size_bytes,
        content_base64=base64.b64encode(data).decode("ascii"),
    )


@router.delete("/evidence/{evidence_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_evidence(evidence_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    """Uploader or admin deletes (Phase 22.3); storage cleanup is best-effort."""
    evidence, task = _load_evidence_or_404(db, evidence_id, user)
    if not (user.role == UserRole.ADMIN or evidence.uploaded_by == user.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions"
        )

    with contextlib.suppress(StorageError):
        get_storage().delete(evidence.storage_path)

    log_action(
        db,
        organization_id=user.organization_id,
        actor_id=user.id,
        entity_type="evidence_attachment",
        entity_id=evidence.id,
        action="evidence.deleted",
        details={"task_id": str(task.id), "filename": evidence.filename},
    )
    db.delete(evidence)
