"""Calendar read schema (Phase 24).

One event per task with a due date in the requested window. Obligations
without a task are intentionally excluded: only tasks are actionable, and
converting an obligation to a task is the deliberate human step (Phase 20).
"""
from __future__ import annotations

import uuid
from datetime import date

from pydantic import BaseModel, ConfigDict


class CalendarEvent(BaseModel):
    """A task rendered on the calendar."""

    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    title: str
    due_date: date
    status: str
    owner_id: uuid.UUID
    owner_email: str
    obligation_type: str | None
    document_id: uuid.UUID | None
    document_filename: str | None
