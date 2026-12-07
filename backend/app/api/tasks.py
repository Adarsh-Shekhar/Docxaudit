"""Tasks API (Phase 20.2–20.5).

Role decision (documented, FR-5.1): `admin` creates and edits tasks ("can
edit anything"); `member` reads tasks and, from Phase 22, attaches evidence
("can be assigned tasks, attach evidence, view obligations"). A member can
therefore be an owner without being able to mutate the task.

Evidence upload lives in `api/evidence.py` (Phase 22).
"""
from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.deps import CurrentUser, DbSession, require_role
from app.models.task import TaskStatus
from app.models.user import UserRole
from app.schemas.audit import TaskAuditEntry
from app.schemas.task import TaskCreate, TaskResponse, TaskUpdate
from app.services import tasks as task_service
from app.services.audit import list_task_audit
from app.services.tasks import ALLOWED_STATUS_TRANSITIONS, TaskError, TaskRecord, is_overdue

router = APIRouter(prefix="/tasks", tags=["tasks"])

_ADMIN_ONLY = [Depends(require_role(UserRole.ADMIN))]

_MAX_LIMIT = 500


def _to_response(record: TaskRecord) -> TaskResponse:
    task = record.task
    return TaskResponse(
        id=task.id,
        obligation_id=task.obligation_id,
        document_id=record.document_id,
        document_filename=record.document_filename,
        title=task.title,
        description=task.description,
        due_date=task.due_date,
        recurrence_rule=task.recurrence_rule or "none",
        lead_time_days=task.lead_time_days,
        owner_id=task.owner_id,
        owner_email=record.owner_email,
        status=task.status.value,
        is_overdue=is_overdue(task),
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


def _http_error(exc: TaskError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


@router.post("", response_model=TaskResponse, status_code=status.HTTP_201_CREATED, dependencies=_ADMIN_ONLY)
def create_task(payload: TaskCreate, user: CurrentUser, db: DbSession) -> TaskResponse:
    """Create a task from a verified obligation (or standalone)."""
    try:
        record = task_service.create_task(db, actor=user, payload=payload)
    except TaskError as exc:
        raise _http_error(exc) from None
    return _to_response(record)


@router.get("", response_model=list[TaskResponse])
def list_tasks(
    user: CurrentUser,
    db: DbSession,
    status_filter: Annotated[
        TaskStatus | None, Query(alias="status", description="open | in_progress | done")
    ] = None,
    owner_id: uuid.UUID | None = None,
    due_from: date | None = None,
    due_to: date | None = None,
    document_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=_MAX_LIMIT)] = 200,
) -> list[TaskResponse]:
    """The org's tasks, filterable by status, owner, due range, source document."""
    if due_from is not None and due_to is not None and due_from > due_to:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="due_from must be on or before due_to",
        )
    try:
        records = task_service.list_tasks(
            db,
            organization_id=user.organization_id,
            status=status_filter,
            owner_id=owner_id,
            due_from=due_from,
            due_to=due_to,
            document_id=document_id,
            limit=limit,
        )
    except TaskError as exc:
        raise _http_error(exc) from None
    return [_to_response(record) for record in records]


@router.get("/{task_id}", response_model=TaskResponse)
def get_task(task_id: uuid.UUID, user: CurrentUser, db: DbSession) -> TaskResponse:
    try:
        record = task_service.get_task_record(db, task_id, user.organization_id)
    except TaskError as exc:
        raise _http_error(exc) from None
    return _to_response(record)


@router.patch("/{task_id}", response_model=TaskResponse, dependencies=_ADMIN_ONLY)
def update_task(
    task_id: uuid.UUID, payload: TaskUpdate, user: CurrentUser, db: DbSession
) -> TaskResponse:
    """Partial update; status transitions are validated (Phase 20.2/20.5)."""
    try:
        task = task_service.get_task(db, task_id, user.organization_id)
        record = task_service.update_task(db, actor=user, task=task, changes=payload)
    except TaskError as exc:
        raise _http_error(exc) from None
    return _to_response(record)


@router.get("/{task_id}/transitions", response_model=list[str])
def allowed_transitions(task_id: uuid.UUID, user: CurrentUser, db: DbSession) -> list[str]:
    """Statuses this task can move to — keeps UI buttons honest (Phase 21.3)."""
    try:
        task = task_service.get_task(db, task_id, user.organization_id)
    except TaskError as exc:
        raise _http_error(exc) from None
    return [s.value for s in sorted(ALLOWED_STATUS_TRANSITIONS[task.status], key=lambda s: s.value)]


@router.get("/{task_id}/audit", response_model=list[TaskAuditEntry])
def task_audit(
    task_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[TaskAuditEntry]:
    """The task's change history: task mutations + evidence events (Phase 23)."""
    try:
        task_service.get_task(db, task_id, user.organization_id)
    except TaskError as exc:
        raise _http_error(exc) from None
    return [
        TaskAuditEntry(
            id=record.entry.id,
            actor_id=record.entry.actor_id,
            actor_email=record.actor_email,
            entity_type=record.entry.entity_type,
            entity_id=record.entry.entity_id,
            action=record.entry.action,
            timestamp=record.entry.timestamp,
            details=record.entry.details,
        )
        for record in list_task_audit(
            db, organization_id=user.organization_id, task_id=task_id, limit=limit
        )
    ]
