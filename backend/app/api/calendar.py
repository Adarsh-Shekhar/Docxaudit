"""Calendar API (Phase 24): one org-scoped date-range read.

`from`/`to` are inclusive UTC calendar days (same convention as the
obligation and task date filters). Ranges wider than 90 days are rejected
so a stray client cannot scan years of history on the free tier.
"""
from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from app.core.deps import CurrentUser, DbSession
from app.schemas.calendar import CalendarEvent
from app.services.calendar import (
    CalendarError,
    CalendarRecord,
    list_calendar_events,
    validate_range,
)

router = APIRouter(tags=["calendar"])


def _to_event(record: CalendarRecord) -> CalendarEvent:
    task = record.task
    assert task.due_date is not None  # filtered in the query
    return CalendarEvent(
        id=task.id,
        title=task.title,
        due_date=task.due_date,
        status=task.status.value,
        owner_id=task.owner_id,
        owner_email=record.owner_email,
        obligation_type=record.obligation_type,
        document_id=record.document_id,
        document_filename=record.document_filename,
    )


@router.get("/calendar", response_model=list[CalendarEvent])
def get_calendar(
    user: CurrentUser,
    db: DbSession,
    from_date: Annotated[date, Query(alias="from", description="Inclusive start date")],
    to_date: Annotated[date, Query(alias="to", description="Inclusive end date")],
) -> list[CalendarEvent]:
    """Tasks due in `[from, to]`, ordered by due date (Phase 24.1)."""
    try:
        validate_range(from_date, to_date)
    except CalendarError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from None
    records = list_calendar_events(
        db, organization_id=user.organization_id, from_date=from_date, to_date=to_date
    )
    return [_to_event(record) for record in records]
