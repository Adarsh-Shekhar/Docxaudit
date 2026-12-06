"""Task schemas (Phase 20).

`recurrence_rule` stays a simple v1 string convention (TRD §4): the values
are constrained here so no other shape can enter the API.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

RecurrenceRule = Literal["none", "yearly", "monthly", "quarterly"]


class TaskCreate(BaseModel):
    """Create a task from an obligation (title optional, derived) or standalone."""

    model_config = ConfigDict(extra="forbid")

    obligation_id: uuid.UUID | None = None
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    due_date: date | None = None
    recurrence_rule: RecurrenceRule | None = None
    lead_time_days: int | None = Field(default=None, ge=1, le=365)
    owner_id: uuid.UUID


class TaskUpdate(BaseModel):
    """Partial update — only fields present in the request are touched.

    `due_date: null` explicitly clears the due date (distinguished with
    `exclude_unset` in the service).
    """

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    due_date: date | None = None
    recurrence_rule: RecurrenceRule | None = None
    lead_time_days: int | None = Field(default=None, ge=1, le=365)
    owner_id: uuid.UUID | None = None
    status: Literal["open", "in_progress", "done"] | None = None


class TaskResponse(BaseModel):
    """A task with its owner, optional source document, and overdue flag."""

    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    obligation_id: uuid.UUID | None
    document_id: uuid.UUID | None
    document_filename: str | None
    title: str
    description: str
    due_date: date | None
    recurrence_rule: str
    lead_time_days: int | None
    owner_id: uuid.UUID
    owner_email: str
    status: str
    is_overdue: bool
    created_at: datetime
    updated_at: datetime
