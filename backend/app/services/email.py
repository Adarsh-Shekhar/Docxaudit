"""Email dispatch (Phase 27.1 / 27.3 / 27.4).

Providers are selected through `EMAIL_PROVIDER` and hidden behind a small
protocol so the rest of the app never imports a vendor SDK. The Resend HTTP
API is the production path; the console provider writes only metadata to the
log and is handy for local demos without a key.

`dispatch_pending_emails` turns `scheduled` email notification rows into
actual messages. Success stamps `sent_at`; failure marks the row `failed` so
the next daily run retries it, and never raises into the scheduler (27.3).
Users who opted out after a row was created are skipped, and completed tasks
are not chased (27.4). Document text is never read here (R-3).
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.notification import Notification, NotificationChannel, NotificationStatus
from app.models.task import Task, TaskStatus
from app.models.user import User
from app.services.email_templates import RenderedEmail, render_task_alert

logger = logging.getLogger(__name__)

_RESEND_ENDPOINT = "https://api.resend.com/emails"
_MAX_ERROR_CHARS = 200


class EmailError(Exception):
    """Base email error."""


class EmailConfigurationError(EmailError):
    """The selected provider is missing credentials."""


class EmailDeliveryError(EmailError):
    """The provider rejected the message or could not be reached."""


@dataclass(frozen=True)
class OutboundEmail:
    """A fully rendered message ready for a provider."""

    to: str
    subject: str
    text_body: str
    html_body: str


class EmailProvider(Protocol):
    """Minimal provider surface; add SMTP/Brevo implementations behind this."""

    name: str

    def send(self, message: OutboundEmail) -> str | None: ...


class ResendProvider:
    """Resend's HTTP API (https://resend.com/docs/api-reference/emails)."""

    name = "resend"

    def __init__(self, *, api_key: str, sender: str, timeout_seconds: int = 10) -> None:
        self._api_key = api_key
        self._sender = sender
        self._timeout = timeout_seconds

    def send(self, message: OutboundEmail) -> str | None:
        if not self._api_key:
            raise EmailConfigurationError("RESEND_API_KEY is not configured")
        payload = {
            "from": self._sender,
            "to": [message.to],
            "subject": message.subject,
            "text": message.text_body,
            "html": message.html_body,
        }
        try:
            response = httpx.post(
                _RESEND_ENDPOINT,
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=self._timeout,
            )
        except httpx.HTTPError as exc:
            raise EmailDeliveryError(f"resend request failed: {exc}") from exc

        if response.status_code >= 400:
            detail = response.text[:_MAX_ERROR_CHARS]
            raise EmailDeliveryError(f"resend returned {response.status_code}: {detail}")

        try:
            body = response.json()
        except ValueError:
            return None
        identifier = body.get("id")
        return identifier if isinstance(identifier, str) else None


class ConsoleProvider:
    """Log-only provider for local/demo use; never sends anything."""

    name = "console"

    def send(self, message: OutboundEmail) -> str | None:
        domain = message.to.rsplit("@", 1)[-1]
        logger.info(
            "console email queued: to_domain=%s subject_chars=%d html_chars=%d",
            domain,
            len(message.subject),
            len(message.html_body),
        )
        return None


def get_provider(settings: Settings | None = None) -> EmailProvider:
    """Build the provider named by `EMAIL_PROVIDER` (defaults to Resend)."""
    resolved = settings or get_settings()
    name = (resolved.email_provider or "resend").strip().lower()
    if name == "console":
        return ConsoleProvider()
    if name == "resend":
        return ResendProvider(
            api_key=resolved.resend_api_key,
            sender=resolved.email_from,
            timeout_seconds=resolved.email_timeout_seconds,
        )
    raise EmailConfigurationError(f"Unsupported EMAIL_PROVIDER: {resolved.email_provider!r}")


def send_email(
    *,
    to: str,
    subject: str,
    text_body: str,
    html_body: str,
    provider: EmailProvider | None = None,
) -> str | None:
    """Send one message; raises `EmailError` subclasses on failure (27.1)."""
    message = OutboundEmail(
        to=to, subject=subject, text_body=text_body, html_body=html_body
    )
    active = provider or get_provider()
    return active.send(message)


@dataclass(frozen=True)
class DispatchResult:
    """Outcome counters for one dispatch pass."""

    sent: int = 0
    failed: int = 0
    skipped: int = 0


def _skip(notification: Notification) -> None:
    """Retire a row without sending (opt-out or task already resolved)."""
    notification.status = NotificationStatus.DISMISSED
    notification.dismissed = True


def dispatch_pending_emails(
    db: Session,
    *,
    now: datetime | None = None,
    provider: EmailProvider | None = None,
    organization_id: uuid.UUID | None = None,
) -> DispatchResult:
    """Send due email notifications, degrading gracefully on errors (27.3).

    `organization_id` confines a manual scan to the caller's org; the daily
    scheduler omits it and covers every org.
    """
    current = now or datetime.now(UTC)
    stmt = (
        select(Notification, Task, User)
        .join(Task, Task.id == Notification.task_id)
        .join(User, User.id == Task.owner_id)
        .where(
            Notification.channel == NotificationChannel.EMAIL,
            Notification.dismissed.is_(False),
            Notification.status.in_(
                (NotificationStatus.SCHEDULED, NotificationStatus.FAILED)
            ),
            Notification.scheduled_for <= current,
        )
    )
    if organization_id is not None:
        stmt = stmt.where(Task.organization_id == organization_id)
    rows = db.execute(stmt.order_by(Notification.scheduled_for)).all()

    active = provider
    if active is None:
        try:
            active = get_provider()
        except EmailError as exc:
            logger.error("email provider misconfigured: %s", exc)
            return DispatchResult(sent=0, failed=len(rows), skipped=0)
    sent = failed = skipped = 0

    for notification, task, owner in rows:
        # Opt-out can happen after the row was scheduled (27.4).
        if not owner.notification_email_enabled:
            _skip(notification)
            skipped += 1
            continue
        if task.status == TaskStatus.DONE or task.due_date is None:
            _skip(notification)
            skipped += 1
            continue

        rendered: RenderedEmail = render_task_alert(
            task_title=task.title,
            task_id=task.id,
            due_date=task.due_date,
            frontend_origin=get_settings().frontend_origin,
            today=current.date(),
        )
        try:
            message_id = send_email(
                to=owner.email,
                subject=rendered.subject,
                text_body=rendered.text_body,
                html_body=rendered.html_body,
                provider=active,
            )
        except EmailError as exc:
            notification.status = NotificationStatus.FAILED
            failed += 1
            logger.warning(
                "email dispatch failed for notification %s via %s: %s",
                notification.id,
                active.name,
                exc,
            )
            continue
        except Exception as exc:  # pragma: no cover - defensive boundary
            notification.status = NotificationStatus.FAILED
            failed += 1
            logger.warning(
                "unexpected email dispatch error for notification %s via %s: %s",
                notification.id,
                active.name,
                type(exc).__name__,
            )
            continue

        notification.status = NotificationStatus.SENT
        notification.sent_at = current
        sent += 1
        logger.info(
            "email sent for notification %s via %s (provider id %s)",
            notification.id,
            active.name,
            message_id or "n/a",
        )

    db.flush()
    return DispatchResult(sent=sent, failed=failed, skipped=skipped)
