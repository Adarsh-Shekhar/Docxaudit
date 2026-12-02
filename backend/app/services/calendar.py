"""Calendar business logic (Phase 24).

Decision (Phase 24.1): the calendar shows tasks only. Obligations become
actionable when a human converts them (Phase 20), so listing raw
obligations here would double-count work that nobody owns yet.

The 90-day range cap (Phase 24.2) bounds free-tier DB compute: a calendar
view never needs more than a few months of events at once.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.obligation import Obligation
from app.models.task import Task
from app.models.user import User

MAX_RANGE_DAYS = 90


class CalendarError(Exception):
    """Range validation failure; the API maps this to 422."""


@dataclass(frozen=True)
class CalendarRecord:
    """A task row plus the display fields the calendar needs."""

    task: Task
    owner_email: str
    obligation_type: str | None
    document_id: uuid.UUID | None
    document_filename: str | None


def validate_range(from_date: date, to_date: date) -> None:
    """Reject inverted ranges and windows wider than `MAX_RANGE_DAYS`."""
    if to_date < from_date:
        raise CalendarError("'to' must be on or after 'from'")
    if (to_date - from_date).days > MAX_RANGE_DAYS:
        raise CalendarError(f"Date range must not exceed {MAX_RANGE_DAYS} days")


def list_calendar_events(
    db: Session,
    *,
    organization_id: uuid.UUID,
    from_date: date,
    to_date: date,
) -> list[CalendarRecord]:
    """Tasks due within the inclusive range, earliest first."""
    rows = db.execute(
        select(Task, User.email, Obligation.obligation_type, Document.id, Document.filename)
        .join(User, User.id == Task.owner_id)
        .outerjoin(Obligation, Obligation.id == Task.obligation_id)
        .outerjoin(Document, Document.id == Obligation.document_id)
        .where(
            Task.organization_id == organization_id,
            Task.due_date.is_not(None),
            Task.due_date >= from_date,
            Task.due_date <= to_date,
        )
        .order_by(Task.due_date.asc(), Task.id.asc())
    ).all()

    return [
        CalendarRecord(
            task=task,
            owner_email=owner_email,
            obligation_type=obligation_type.value if obligation_type is not None else None,
            document_id=document_id,
            document_filename=document_filename,
        )
        for task, owner_email, obligation_type, document_id, document_filename in rows
    ]
