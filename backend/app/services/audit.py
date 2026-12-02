"""Audit service (Phase 5.4; generalized in Phase 23).

Every mutating endpoint writes through `log_action`. Phase 23 adds the
read side: the per-task timeline combines task events with evidence events
for that task (including evidence that has since been deleted, which is why
the lookup goes through `details.task_id` rather than surviving rows).
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.user import User

_MAX_TASK_AUDIT_LIMIT = 200


def log_action(
    db: Session,
    *,
    organization_id: uuid.UUID,
    actor_id: uuid.UUID,
    entity_type: str,
    entity_id: uuid.UUID,
    action: str,
    details: dict[str, Any] | None = None,
) -> None:
    """Write one audit row. Fails loudly on error — mutations must be auditable."""
    db.add(
        AuditLog(
            organization_id=organization_id,
            actor_id=actor_id,
            entity_type=entity_type,
            entity_id=entity_id,
            action=action,
            details=details,
        )
    )


@dataclass(frozen=True)
class AuditRecord:
    """An audit row paired with the actor's email for display."""

    entry: AuditLog
    actor_email: str


def list_task_audit(
    db: Session,
    *,
    organization_id: uuid.UUID,
    task_id: uuid.UUID,
    limit: int = 50,
) -> list[AuditRecord]:
    """Task events plus evidence events whose `details.task_id` matches.

    JSON path comparison is portable across PostgreSQL (JSONB `->>`) and
    SQLite (JSON1), which keeps the endpoint honest in tests and production.
    """
    capped = max(1, min(limit, _MAX_TASK_AUDIT_LIMIT))
    rows = db.execute(
        select(AuditLog, User.email)
        .join(User, User.id == AuditLog.actor_id)
        .where(
            AuditLog.organization_id == organization_id,
            or_(
                and_(AuditLog.entity_type == "task", AuditLog.entity_id == task_id),
                and_(
                    AuditLog.entity_type == "evidence_attachment",
                    AuditLog.details["task_id"].as_string() == str(task_id),
                ),
            ),
        )
        .order_by(AuditLog.timestamp.desc())
        .limit(capped)
    ).all()
    return [AuditRecord(entry=entry, actor_email=email) for entry, email in rows]
