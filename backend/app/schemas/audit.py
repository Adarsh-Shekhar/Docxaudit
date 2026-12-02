"""Audit read schemas (Phase 23).

The org-wide feed (`/orgs/me/audit`) returns raw `AuditEntry` rows; the
per-task timeline adds `actor_email` and `details` so the UI can render
human sentences ("Rahul changed status to Done") without a second lookup.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class TaskAuditEntry(BaseModel):
    """One audit event relevant to a task (task mutation or its evidence)."""

    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    actor_id: uuid.UUID
    actor_email: str
    entity_type: str
    entity_id: uuid.UUID
    action: str
    timestamp: datetime
    details: dict[str, Any] | None
