"""Task business logic (Phase 20.1).

Separation of concerns: this module owns validation and state (owner/org
checks, obligation scoping, status-transition rules, overdue computation,
audit details). The API layer only maps `TaskError`s to HTTP responses.

Status transitions (documented, PRD FR-3.1 only names the three states):

    open        -> in_progress | done
    in_progress -> open | done
    done        -> open            (reopen; done -> in_progress is rejected)
    same status -> 409 Conflict    (not a silent no-op)
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.obligation import Obligation
from app.models.task import Task, TaskStatus
from app.models.user import User
from app.schemas.task import TaskCreate, TaskUpdate
from app.services.audit import log_action
from app.services.recurrence import create_next_occurrence

ALLOWED_STATUS_TRANSITIONS: dict[TaskStatus, frozenset[TaskStatus]] = {
    TaskStatus.OPEN: frozenset({TaskStatus.IN_PROGRESS, TaskStatus.DONE}),
    TaskStatus.IN_PROGRESS: frozenset({TaskStatus.OPEN, TaskStatus.DONE}),
    TaskStatus.DONE: frozenset({TaskStatus.OPEN}),
}


class TaskError(Exception):
    """Base business error; the API layer maps `status_code`/`message`."""

    status_code: int = 422


class TaskNotFoundError(TaskError):
    status_code = 404


class TaskValidationError(TaskError):
    status_code = 422


class TaskConflictError(TaskError):
    status_code = 409


@dataclass(frozen=True)
class TaskRecord:
    """A task row plus the display fields the API returns."""

    task: Task
    owner_email: str
    document_id: uuid.UUID | None
    document_filename: str | None


def _today() -> date:
    return datetime.now(UTC).date()


def is_overdue(task: Task) -> bool:
    """Past due dates are allowed but flagged (Phase 20.4)."""
    return task.status != TaskStatus.DONE and task.due_date is not None and task.due_date < _today()


def _resolve_owner(db: Session, owner_id: uuid.UUID, organization_id: uuid.UUID) -> User:
    owner = db.get(User, owner_id)
    if owner is None or owner.organization_id != organization_id:
        # Single message: do not leak whether the user exists elsewhere.
        raise TaskValidationError("owner_id must reference a user in your organization")
    return owner


def _resolve_obligation(
    db: Session, obligation_id: uuid.UUID, organization_id: uuid.UUID
) -> Obligation:
    obligation = db.execute(
        select(Obligation)
        .join(Document, Document.id == Obligation.document_id)
        .where(
            Obligation.id == obligation_id,
            Document.organization_id == organization_id,
        )
    ).scalar_one_or_none()
    if obligation is None:
        raise TaskNotFoundError("Obligation not found")
    return obligation


def _record(db: Session, task: Task) -> TaskRecord:
    row = db.execute(
        select(User.email, Document.id, Document.filename)
        .select_from(Task)
        .join(User, User.id == Task.owner_id)
        .outerjoin(Obligation, Obligation.id == Task.obligation_id)
        .outerjoin(Document, Document.id == Obligation.document_id)
        .where(Task.id == task.id)
    ).one()
    owner_email, document_id, document_filename = row
    return TaskRecord(
        task=task,
        owner_email=owner_email,
        document_id=document_id,
        document_filename=document_filename,
    )


def create_task(db: Session, *, actor: User, payload: TaskCreate) -> TaskRecord:
    """Create a task, optionally from a verified obligation (FR-3.1)."""
    organization_id = actor.organization_id
    _resolve_owner(db, payload.owner_id, organization_id)

    obligation: Obligation | None = None
    if payload.obligation_id is not None:
        obligation = _resolve_obligation(db, payload.obligation_id, organization_id)

    title = (payload.title or "").strip()
    if not title:
        if obligation is None:
            raise TaskValidationError("title is required when no obligation_id is given")
        # Pre-fill from the obligation; the UI lets the human edit it (Phase 21.2).
        title = obligation.description[:255]

    description = payload.description
    if description is None:
        description = obligation.description if obligation is not None else ""

    task = Task(
        organization_id=organization_id,
        obligation_id=obligation.id if obligation is not None else None,
        title=title,
        description=description,
        due_date=payload.due_date,
        recurrence_rule=payload.recurrence_rule or "none",
        lead_time_days=payload.lead_time_days,
        owner_id=payload.owner_id,
        status=TaskStatus.OPEN,
    )
    db.add(task)
    db.flush()

    log_action(
        db,
        organization_id=organization_id,
        actor_id=actor.id,
        entity_type="task",
        entity_id=task.id,
        action="task.created",
        details={
            "title": task.title,
            "obligation_id": str(task.obligation_id) if task.obligation_id else None,
            "owner_id": str(task.owner_id),
            "due_date": task.due_date.isoformat() if task.due_date else None,
            "recurrence_rule": task.recurrence_rule,
            "lead_time_days": task.lead_time_days,
        },
    )
    return _record(db, task)


def _jsonable(value: Any) -> Any:
    if isinstance(value, TaskStatus):
        return value.value
    if isinstance(value, date):
        return value.isoformat()
    return value


def update_task(
    db: Session, *, actor: User, task: Task, changes: TaskUpdate
) -> TaskRecord:
    """Apply a partial update with status-transition validation (FR-3.5)."""
    provided = changes.model_dump(exclude_unset=True)
    if not provided:
        raise TaskValidationError("No changes provided")

    organization_id = actor.organization_id
    if "owner_id" in provided and provided["owner_id"] is not None:
        _resolve_owner(db, provided["owner_id"], organization_id)

    if "title" in provided:
        title = (provided["title"] or "").strip()
        if not title:
            raise TaskValidationError("title must not be blank")
        provided["title"] = title
        # None/absent handled below; an explicit null title is rejected here.

    new_status: TaskStatus | None = None
    if "status" in provided and provided["status"] is not None:
        new_status = TaskStatus(provided["status"])
        if new_status == task.status:
            raise TaskConflictError(f"Task is already {new_status.value}")
        if new_status not in ALLOWED_STATUS_TRANSITIONS[task.status]:
            raise TaskConflictError(
                f"Cannot move a task from {task.status.value} to {new_status.value}"
            )

    field_changes: dict[str, dict[str, Any]] = {}
    for field in ("title", "description", "due_date", "recurrence_rule", "lead_time_days", "owner_id"):
        if field not in provided:
            continue
        old = getattr(task, field)
        new = provided[field]
        if new is None and field in ("title", "owner_id"):
            raise TaskValidationError(f"{field} must not be null")
        if field == "description" and new is None:
            new = ""
        if field == "recurrence_rule" and new is None:
            new = "none"
        if old != new:
            field_changes[field] = {"from": _jsonable(old), "to": _jsonable(new)}
            setattr(task, field, new)

    if new_status is not None and new_status != task.status:
        field_changes["status"] = {"from": task.status.value, "to": new_status.value}
        task.status = new_status

    if not field_changes:
        # Nothing actually changed (same values supplied) — still a valid call.
        return _record(db, task)

    db.flush()
    log_action(
        db,
        organization_id=organization_id,
        actor_id=actor.id,
        entity_type="task",
        entity_id=task.id,
        action="task.updated",
        details={"changes": field_changes},
    )
    # Phase 29.2: closing a recurring task opens the next occurrence.
    if new_status == TaskStatus.DONE:
        create_next_occurrence(db, actor=actor, task=task)
    return _record(db, task)


def get_task(db: Session, task_id: uuid.UUID, organization_id: uuid.UUID) -> Task:
    task = db.get(Task, task_id)
    if task is None or task.organization_id != organization_id:
        raise TaskNotFoundError("Task not found")
    return task


def get_task_record(db: Session, task_id: uuid.UUID, organization_id: uuid.UUID) -> TaskRecord:
    return _record(db, get_task(db, task_id, organization_id))


def list_tasks(
    db: Session,
    *,
    organization_id: uuid.UUID,
    status: TaskStatus | None = None,
    owner_id: uuid.UUID | None = None,
    due_from: date | None = None,
    due_to: date | None = None,
    document_id: uuid.UUID | None = None,
    limit: int = 200,
) -> list[TaskRecord]:
    """Org-scoped task list, soonest due first with undated tasks last."""
    if due_from is not None and due_to is not None and due_from > due_to:
        raise TaskValidationError("due_from must not be after due_to")

    stmt = (
        select(Task, User.email, Document.id, Document.filename)
        .join(User, User.id == Task.owner_id)
        .outerjoin(Obligation, Obligation.id == Task.obligation_id)
        .outerjoin(Document, Document.id == Obligation.document_id)
        .where(Task.organization_id == organization_id)
        .order_by(
            Task.due_date.is_(None).asc(),
            Task.due_date.asc(),
            Task.created_at.desc(),
        )
        .limit(limit)
    )
    if status is not None:
        stmt = stmt.where(Task.status == status)
    if owner_id is not None:
        stmt = stmt.where(Task.owner_id == owner_id)
    if due_from is not None:
        stmt = stmt.where(Task.due_date >= due_from)
    if due_to is not None:
        stmt = stmt.where(Task.due_date <= due_to)
    if document_id is not None:
        stmt = stmt.where(Document.id == document_id)

    return [
        TaskRecord(
            task=task,
            owner_email=owner_email,
            document_id=document_id_,
            document_filename=document_filename,
        )
        for task, owner_email, document_id_, document_filename in db.execute(stmt).all()
    ]
