"""Notification scheduling and read model (Phase 26).

The daily scan (Phase 26.1) walks open tasks and creates one notification
per channel and lead time once the alert date arrives. It is idempotent:
re-running the scan finds the existing row via its unique
`(task_id, channel, lead_time_days, scheduled_for)` key (Phase 26.5).

Lead-time resolution (Phase 26.2), most specific first:

    task.lead_time_days
    → default for the obligation type (settings)
    → the owner's preference
    → global default (settings)

In-app rows are delivered immediately (`sent`); email rows wait for the
Phase 27 dispatcher (`scheduled`). Channel opt-outs live on the user.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.extracted_clause import ObligationType
from app.models.notification import Notification, NotificationChannel, NotificationStatus
from app.models.obligation import Obligation
from app.models.task import Task, TaskStatus
from app.models.user import User
from app.services.audit import log_action

SCAN_HOUR_UTC = 8
_MAX_LIMIT = 200


class NotificationError(Exception):
    """Base business error; the API maps `status_code`/`message`."""

    status_code: int = 422


class NotificationNotFoundError(NotificationError):
    status_code = 404


class NotificationValidationError(NotificationError):
    status_code = 422


class NotificationConflictError(NotificationError):
    status_code = 409


@dataclass(frozen=True)
class NotificationRecord:
    """A notification row plus the task title for display."""

    notification: Notification
    task_title: str


@dataclass(frozen=True)
class PreferencesRecord:
    """The caller's notification defaults and channel opt-ins."""

    lead_time_days: int | None
    email_enabled: bool
    in_app_enabled: bool


def resolve_lead_time_days(
    task: Task,
    obligation_type: ObligationType | None,
    owner: User,
    settings: Settings | None = None,
) -> int:
    """Task override → type default → user preference → global default."""
    if task.lead_time_days is not None:
        return task.lead_time_days

    resolved = settings or get_settings()
    if obligation_type is not None:
        type_default = resolved.notification_lead_days_by_type.get(obligation_type.value)
        if type_default is not None:
            return type_default
    if owner.notification_lead_time_days is not None:
        return owner.notification_lead_time_days
    return resolved.notification_default_lead_time_days


def scan_due_notifications(
    db: Session,
    *,
    now: datetime | None = None,
    organization_id: uuid.UUID | None = None,
) -> list[Notification]:
    """Create missing notifications for tasks inside their alert window.

    Returns the freshly created rows. The caller commits; the manual API
    trigger relies on the request session, the scheduler commits itself.
    """
    current = now or datetime.now(UTC)
    today = current.date()

    stmt = (
        select(Task, User, Obligation.obligation_type)
        .join(User, User.id == Task.owner_id)
        .outerjoin(Obligation, Obligation.id == Task.obligation_id)
        .where(Task.due_date.is_not(None), Task.status != TaskStatus.DONE)
    )
    if organization_id is not None:
        stmt = stmt.where(Task.organization_id == organization_id)

    created: list[Notification] = []
    for task, owner, obligation_type in db.execute(stmt).all():
        if task.due_date is None:  # defensive; filtered above
            continue
        lead_time_days = resolve_lead_time_days(task, obligation_type, owner)
        alert_date = task.due_date - timedelta(days=lead_time_days)
        if alert_date > today:
            continue

        scheduled_for = datetime.combine(alert_date, time(SCAN_HOUR_UTC), tzinfo=UTC)
        channels: list[NotificationChannel] = []
        if owner.notification_in_app_enabled:
            channels.append(NotificationChannel.IN_APP)
        if owner.notification_email_enabled:
            channels.append(NotificationChannel.EMAIL)

        for channel in channels:
            exists = db.execute(
                select(Notification.id).where(
                    Notification.task_id == task.id,
                    Notification.channel == channel,
                    Notification.lead_time_days == lead_time_days,
                    Notification.scheduled_for == scheduled_for,
                )
            ).first()
            if exists is not None:
                continue
            delivered = channel == NotificationChannel.IN_APP
            notification = Notification(
                task_id=task.id,
                channel=channel,
                lead_time_days=lead_time_days,
                scheduled_for=scheduled_for,
                status=NotificationStatus.SENT if delivered else NotificationStatus.SCHEDULED,
                sent_at=current if delivered else None,
            )
            # Savepoint per row: if another scan inserted the same unique key
            # between our SELECT and INSERT, only this row is discarded instead
            # of aborting (and losing) the whole run.
            try:
                with db.begin_nested():
                    db.add(notification)
            except IntegrityError:
                continue
            created.append(notification)

    db.flush()
    return created


def _record(notification: Notification, task_title: str) -> NotificationRecord:
    return NotificationRecord(notification=notification, task_title=task_title)


def list_notifications(
    db: Session,
    *,
    organization_id: uuid.UUID,
    read: bool | None = None,
    channel: NotificationChannel | None = None,
    include_snoozed: bool = False,
    limit: int = 100,
) -> list[NotificationRecord]:
    """Org-scoped centre: unread first, newest alert first."""
    capped = max(1, min(limit, _MAX_LIMIT))
    stmt = (
        select(Notification, Task.title)
        .join(Task, Task.id == Notification.task_id)
        .where(
            Task.organization_id == organization_id,
            Notification.dismissed.is_(False),
        )
    )
    if channel is not None:
        stmt = stmt.where(Notification.channel == channel)
    if read is True:
        stmt = stmt.where(Notification.read_at.is_not(None))
    elif read is False:
        stmt = stmt.where(Notification.read_at.is_(None))
    if not include_snoozed:
        now = datetime.now(UTC)
        stmt = stmt.where(
            or_(Notification.snoozed_until.is_(None), Notification.snoozed_until <= now)
        )
    rows = db.execute(
        stmt.order_by(Notification.read_at.is_not(None), Notification.scheduled_for.desc())
        .limit(capped)
    ).all()
    return [_record(notification, title) for notification, title in rows]


def _load(db: Session, notification_id: uuid.UUID, organization_id: uuid.UUID) -> NotificationRecord:
    row = db.execute(
        select(Notification, Task.title)
        .join(Task, Task.id == Notification.task_id)
        .where(
            Notification.id == notification_id,
            Task.organization_id == organization_id,
        )
    ).first()
    if row is None:
        raise NotificationNotFoundError("Notification not found")
    notification, title = row
    return _record(notification, title)


def mark_read(
    db: Session, *, notification_id: uuid.UUID, organization_id: uuid.UUID
) -> NotificationRecord:
    record = _load(db, notification_id, organization_id)
    if record.notification.read_at is None:
        record.notification.read_at = datetime.now(UTC)
        db.flush()
    return record


def dismiss(
    db: Session, *, notification_id: uuid.UUID, organization_id: uuid.UUID
) -> NotificationRecord:
    """Hide from the centre without changing the task's due date (FR-4.5)."""
    record = _load(db, notification_id, organization_id)
    if not record.notification.dismissed:
        record.notification.dismissed = True
        record.notification.status = NotificationStatus.DISMISSED
        db.flush()
    return record


def snooze(
    db: Session,
    *,
    notification_id: uuid.UUID,
    organization_id: uuid.UUID,
    days: int | None = None,
    until: date | None = None,
) -> NotificationRecord:
    """Hide until a future day; the task itself is untouched (FR-4.5)."""
    record = _load(db, notification_id, organization_id)
    if record.notification.dismissed:
        raise NotificationConflictError("A dismissed notification cannot be snoozed")

    now = datetime.now(UTC)
    if (days is None) == (until is None):
        raise NotificationValidationError("provide exactly one of days or until")
    if days is not None:
        snoozed_until = now + timedelta(days=days)
    else:
        assert until is not None
        snoozed_until = datetime.combine(until, time(SCAN_HOUR_UTC), tzinfo=UTC)
        if snoozed_until <= now:
            raise NotificationValidationError("until must be in the future")

    record.notification.snoozed_until = snoozed_until
    db.flush()
    return record


def get_preferences(user: User) -> PreferencesRecord:
    return PreferencesRecord(
        lead_time_days=user.notification_lead_time_days,
        email_enabled=user.notification_email_enabled,
        in_app_enabled=user.notification_in_app_enabled,
    )


def update_preferences(
    db: Session,
    *,
    user: User,
    lead_time_days: int | None,
    lead_time_days_set: bool,
    email_enabled: bool | None,
    in_app_enabled: bool | None,
) -> PreferencesRecord:
    """Apply a partial update and audit it (mutations stay auditable)."""
    changes: dict[str, dict[str, Any]] = {}
    if lead_time_days_set and user.notification_lead_time_days != lead_time_days:
        changes["lead_time_days"] = {
            "from": user.notification_lead_time_days,
            "to": lead_time_days,
        }
        user.notification_lead_time_days = lead_time_days
    if email_enabled is not None and user.notification_email_enabled != email_enabled:
        changes["email_enabled"] = {
            "from": user.notification_email_enabled,
            "to": email_enabled,
        }
        user.notification_email_enabled = email_enabled
    if in_app_enabled is not None and user.notification_in_app_enabled != in_app_enabled:
        changes["in_app_enabled"] = {
            "from": user.notification_in_app_enabled,
            "to": in_app_enabled,
        }
        user.notification_in_app_enabled = in_app_enabled

    if changes:
        log_action(
            db,
            organization_id=user.organization_id,
            actor_id=user.id,
            entity_type="user_preferences",
            entity_id=user.id,
            action="notification.preferences_updated",
            details={"changes": changes},
        )
        db.flush()
    return get_preferences(user)
