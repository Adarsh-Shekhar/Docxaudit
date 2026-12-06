"""Notification schemas (Phase 26).

The in-app center shows task notifications for the caller's organization.
Snoozing hides a row until a chosen day without touching the task's due
date; dismissing removes it from the center but keeps the audit-visible
task intact (FR-4.5).
"""
from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class NotificationResponse(BaseModel):
    """One notification row plus the task title for display."""

    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    task_id: uuid.UUID
    task_title: str
    channel: str
    lead_time_days: int | None
    scheduled_for: datetime
    sent_at: datetime | None
    status: str
    read_at: datetime | None
    snoozed_until: datetime | None
    dismissed: bool


class SnoozeRequest(BaseModel):
    """Snooze for `days` or until an inclusive calendar day (one required)."""

    model_config = ConfigDict(extra="forbid")

    days: int | None = Field(default=None, ge=1, le=365)
    until: date | None = None

    @model_validator(mode="after")
    def _exactly_one(self) -> Self:
        if (self.days is None) == (self.until is None):
            raise ValueError("provide exactly one of days or until")
        return self


class PreferencesResponse(BaseModel):
    """The caller's notification defaults and channel opt-ins."""

    model_config = ConfigDict(extra="forbid")

    lead_time_days: int | None
    email_enabled: bool
    in_app_enabled: bool


class PreferencesUpdate(BaseModel):
    """Partial preference update; `lead_time_days: null` clears the override."""

    model_config = ConfigDict(extra="forbid")

    lead_time_days: int | None = Field(default=None, ge=1, le=365)
    email_enabled: bool | None = None
    in_app_enabled: bool | None = None

    @model_validator(mode="after")
    def _at_least_one(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("provide at least one preference")
        return self


class ScanResponse(BaseModel):
    """Result of a manual scan (admin demo/debug helper)."""

    model_config = ConfigDict(extra="forbid")

    created: int
    emails_sent: int = 0
    emails_failed: int = 0
    emails_skipped: int = 0
