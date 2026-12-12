"""In-app notifications (Phase 26.3–26.5).

Read state (read/snooze/dismiss) is deliberately not written to the audit
log: it is per-user UI state, not a change to the data of record. Preference
changes are audited because they alter alert behavior.

`POST /notifications/scan` is an admin-only manual trigger for demos and
tests; the daily job does the same work in the background (Phase 26.1).
"""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.deps import CurrentUser, DbSession, require_role
from app.models.notification import NotificationChannel
from app.models.user import UserRole
from app.schemas.notification import (
    NotificationResponse,
    PreferencesResponse,
    PreferencesUpdate,
    ScanResponse,
    SnoozeRequest,
)
from app.services import notifications as notification_service
from app.services.email import dispatch_pending_emails
from app.services.notifications import (
    NotificationError,
    NotificationRecord,
    PreferencesRecord,
)

router = APIRouter(prefix="/notifications", tags=["notifications"])

_ADMIN_ONLY = [Depends(require_role(UserRole.ADMIN))]


def _to_response(record: NotificationRecord) -> NotificationResponse:
    notification = record.notification
    return NotificationResponse(
        id=notification.id,
        task_id=notification.task_id,
        task_title=record.task_title,
        channel=notification.channel.value,
        lead_time_days=notification.lead_time_days,
        scheduled_for=notification.scheduled_for,
        sent_at=notification.sent_at,
        status=notification.status.value,
        read_at=notification.read_at,
        snoozed_until=notification.snoozed_until,
        dismissed=notification.dismissed,
    )


def _to_preferences(record: PreferencesRecord) -> PreferencesResponse:
    return PreferencesResponse(
        lead_time_days=record.lead_time_days,
        email_enabled=record.email_enabled,
        in_app_enabled=record.in_app_enabled,
    )


def _http_error(exc: NotificationError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


@router.get("", response_model=list[NotificationResponse])
def list_notifications(
    user: CurrentUser,
    db: DbSession,
    read: bool | None = None,
    channel: NotificationChannel | None = None,
    include_snoozed: bool = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> list[NotificationResponse]:
    """Unread first, newest alert first; snoozed rows are hidden by default."""
    records = notification_service.list_notifications(
        db,
        organization_id=user.organization_id,
        read=read,
        channel=channel,
        include_snoozed=include_snoozed,
        limit=limit,
    )
    return [_to_response(record) for record in records]


@router.patch("/preferences", response_model=PreferencesResponse)
def update_preferences(
    payload: PreferencesUpdate, user: CurrentUser, db: DbSession
) -> PreferencesResponse:
    """Update the caller's default lead time and channel opt-ins."""
    record = notification_service.update_preferences(
        db,
        user=user,
        lead_time_days=payload.lead_time_days,
        lead_time_days_set="lead_time_days" in payload.model_fields_set,
        email_enabled=payload.email_enabled,
        in_app_enabled=payload.in_app_enabled,
    )
    return _to_preferences(record)


@router.post("/scan", response_model=ScanResponse, dependencies=_ADMIN_ONLY)
def run_scan(user: CurrentUser, db: DbSession) -> ScanResponse:
    """Scan the caller's organization now and dispatch due emails (idempotent)."""
    created = notification_service.scan_due_notifications(
        db, organization_id=user.organization_id
    )
    db.flush()
    dispatched = dispatch_pending_emails(db, organization_id=user.organization_id)
    return ScanResponse(
        created=len(created),
        emails_sent=dispatched.sent,
        emails_failed=dispatched.failed,
        emails_skipped=dispatched.skipped,
    )


@router.patch("/{notification_id}/read", response_model=NotificationResponse)
def mark_read(
    notification_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> NotificationResponse:
    try:
        record = notification_service.mark_read(
            db, notification_id=notification_id, organization_id=user.organization_id
        )
    except NotificationError as exc:
        raise _http_error(exc) from None
    return _to_response(record)


@router.post("/{notification_id}/dismiss", response_model=NotificationResponse)
def dismiss(
    notification_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> NotificationResponse:
    try:
        record = notification_service.dismiss(
            db, notification_id=notification_id, organization_id=user.organization_id
        )
    except NotificationError as exc:
        raise _http_error(exc) from None
    return _to_response(record)


@router.post("/{notification_id}/snooze", response_model=NotificationResponse)
def snooze(
    notification_id: uuid.UUID,
    payload: SnoozeRequest,
    user: CurrentUser,
    db: DbSession,
) -> NotificationResponse:
    try:
        record = notification_service.snooze(
            db,
            notification_id=notification_id,
            organization_id=user.organization_id,
            days=payload.days,
            until=payload.until,
        )
    except NotificationError as exc:
        raise _http_error(exc) from None
    return _to_response(record)


@router.get("/preferences", response_model=PreferencesResponse)
def get_preferences(user: CurrentUser) -> PreferencesResponse:
    """Read the caller's notification defaults."""
    return _to_preferences(notification_service.get_preferences(user))
