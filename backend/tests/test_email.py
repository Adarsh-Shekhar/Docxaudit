"""Email dispatch tests (Phase 27.5): rendered content, success/failure,
retry, opt-out, completed tasks, and provider selection.

The provider is a recording fake; no network call is ever made.
"""
from __future__ import annotations

from collections.abc import Generator
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.models.notification import Notification, NotificationChannel, NotificationStatus
from app.services.email import (
    ConsoleProvider,
    DispatchResult,
    EmailConfigurationError,
    EmailDeliveryError,
    OutboundEmail,
    ResendProvider,
    dispatch_pending_emails,
    get_provider,
)
from app.services.email_templates import render_task_alert

ADMIN_EMAIL = "mail-admin@example.com"


def _auth(token: object) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _in_days(days: int) -> str:
    return (datetime.now(UTC).date() + timedelta(days=days)).isoformat()


class RecordingProvider:
    """Collects messages and can be told to fail once."""

    name = "recording"

    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.messages: list[OutboundEmail] = []

    def send(self, message: OutboundEmail) -> str | None:
        self.messages.append(message)
        if self.fail:
            raise EmailDeliveryError("provider unavailable")
        return "msg_test_1"


@pytest.fixture(name="db_session")
def db_session_fixture(db_engine) -> Generator[Session, None, None]:
    factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    session = factory()
    yield session
    session.close()


@pytest.fixture(name="mail_setup")
def mail_setup_fixture(client: TestClient) -> dict[str, str]:
    reg = client.post(
        "/auth/register",
        json={
            "email": ADMIN_EMAIL,
            "password": "S3cure-passphrase",
            "organization_name": "Mail Org",
        },
    )
    assert reg.status_code == 201
    admin = reg.json()["access_token"]
    admin_id = client.get("/users/me", headers=_auth(admin)).json()["id"]
    return {"admin": admin, "admin_id": admin_id}


def _create_task(
    client: TestClient, token: object, owner_id: str, *, due_days: int = 1
) -> dict[str, object]:
    response = client.post(
        "/tasks",
        headers=_auth(token),
        json={
            "title": "Renew compliance certificate",
            "due_date": _in_days(due_days),
            "owner_id": owner_id,
        },
    )
    assert response.status_code == 201, response.json()
    return response.json()


def _scan(client: TestClient, token: object) -> None:
    response = client.post("/notifications/scan", headers=_auth(token))
    assert response.status_code == 200
    assert response.json()["created"] == 2


def _email_row(client: TestClient, token: object) -> dict[str, object]:
    items = client.get("/notifications", headers=_auth(token)).json()
    return next(item for item in items if item["channel"] == "email")


def test_dispatch_sends_rendered_email_once(
    mail_setup: dict[str, str], client: TestClient, db_session: Session
) -> None:
    _create_task(client, mail_setup["admin"], mail_setup["admin_id"])
    _scan(client, mail_setup["admin"])

    provider = RecordingProvider()
    result = dispatch_pending_emails(db_session, provider=provider)
    db_session.commit()

    assert result == DispatchResult(sent=1, failed=0, skipped=0)
    assert len(provider.messages) == 1
    message = provider.messages[0]
    assert message.to == ADMIN_EMAIL
    assert "Renew compliance certificate" in message.subject
    assert "not legal advice" in message.text_body
    assert "/tasks/" in message.text_body
    # Contract text is never fetched or embedded (R-3).
    assert "agreement" not in message.text_body.lower()

    row = _email_row(client, mail_setup["admin"])
    assert row["status"] == "sent"
    assert row["sent_at"] is not None

    # Nothing left to send.
    again = dispatch_pending_emails(db_session, provider=provider)
    db_session.commit()
    assert again == DispatchResult(sent=0, failed=0, skipped=0)
    assert len(provider.messages) == 1


def test_failure_marks_failed_and_retries_next_run(
    mail_setup: dict[str, str], client: TestClient, db_session: Session
) -> None:
    _create_task(client, mail_setup["admin"], mail_setup["admin_id"])
    _scan(client, mail_setup["admin"])

    failing = RecordingProvider(fail=True)
    result = dispatch_pending_emails(db_session, provider=failing)
    db_session.commit()

    # Graceful: the job reports the failure instead of raising (27.3).
    assert result == DispatchResult(sent=0, failed=1, skipped=0)
    row = _email_row(client, mail_setup["admin"])
    assert row["status"] == "failed"
    assert row["sent_at"] is None

    retry = RecordingProvider()
    second = dispatch_pending_emails(db_session, provider=retry)
    db_session.commit()

    assert second == DispatchResult(sent=1, failed=0, skipped=0)
    assert len(retry.messages) == 1
    assert _email_row(client, mail_setup["admin"])["status"] == "sent"


def test_opt_out_after_scheduling_is_skipped(
    mail_setup: dict[str, str], client: TestClient, db_session: Session
) -> None:
    _create_task(client, mail_setup["admin"], mail_setup["admin_id"])
    _scan(client, mail_setup["admin"])

    disabled = client.patch(
        "/notifications/preferences",
        headers=_auth(mail_setup["admin"]),
        json={"email_enabled": False},
    )
    assert disabled.status_code == 200

    provider = RecordingProvider()
    result = dispatch_pending_emails(db_session, provider=provider)
    db_session.commit()

    assert result == DispatchResult(sent=0, failed=0, skipped=1)
    assert provider.messages == []
    stored = db_session.scalars(
        select(Notification).where(Notification.channel == NotificationChannel.EMAIL)
    ).one()
    assert stored.dismissed is True
    assert stored.status == NotificationStatus.DISMISSED


def test_completed_task_is_not_emailed(
    mail_setup: dict[str, str], client: TestClient, db_session: Session
) -> None:
    task = _create_task(client, mail_setup["admin"], mail_setup["admin_id"])
    _scan(client, mail_setup["admin"])

    done = client.patch(
        f"/tasks/{task['id']}",
        headers=_auth(mail_setup["admin"]),
        json={"status": "done"},
    )
    assert done.status_code == 200

    provider = RecordingProvider()
    result = dispatch_pending_emails(db_session, provider=provider)
    db_session.commit()

    assert result == DispatchResult(sent=0, failed=0, skipped=1)
    assert provider.messages == []


def test_console_provider_selected_and_invalid_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "email_provider", "console")
    assert isinstance(get_provider(), ConsoleProvider)

    monkeypatch.setattr(settings, "email_provider", "carrier-pigeon")
    with pytest.raises(EmailConfigurationError):
        get_provider()


def test_missing_resend_key_is_a_configuration_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "email_provider", "resend")
    monkeypatch.setattr(settings, "resend_api_key", "")
    with pytest.raises(EmailConfigurationError):
        get_provider().send(
            OutboundEmail(to="x@example.com", subject="s", text_body="t", html_body="<p>h</p>")
        )


def test_template_escapes_title_and_states_disclaimer() -> None:
    rendered = render_task_alert(
        task_title='Renew <b>"certificate"</b> & review',
        task_id="abc-123",
        due_date=date.today() + timedelta(days=2),
        frontend_origin="https://app.example.com",
    )
    assert "<b>" not in rendered.html_body
    assert "&lt;b&gt;" in rendered.html_body
    assert "&amp;" in rendered.html_body
    assert "not legal advice" in rendered.html_body
    assert "https://app.example.com/tasks/abc-123" in rendered.text_body
    assert "due in 2 days" in rendered.text_body


def test_sent_rows_stay_sent_after_preference_toggle(
    mail_setup: dict[str, str], client: TestClient, db_session: Session
) -> None:
    _create_task(client, mail_setup["admin"], mail_setup["admin_id"])
    _scan(client, mail_setup["admin"])

    provider = RecordingProvider()
    assert dispatch_pending_emails(db_session, provider=provider).sent == 1
    db_session.commit()

    client.patch(
        "/notifications/preferences",
        headers=_auth(mail_setup["admin"]),
        json={"email_enabled": False},
    )
    client.patch(
        "/notifications/preferences",
        headers=_auth(mail_setup["admin"]),
        json={"email_enabled": True},
    )
    after = dispatch_pending_emails(db_session, provider=provider)
    db_session.commit()

    assert after.sent == 0
    assert len(provider.messages) == 1
    stored = db_session.get(Notification, _uuid_of_email_row(client, mail_setup["admin"]))
    assert stored is not None
    assert stored.channel == NotificationChannel.EMAIL
    assert stored.status == NotificationStatus.SENT


def test_resend_provider_posts_expected_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    class FakeResponse:
        status_code = 200
        text = ""

        def json(self) -> dict[str, str]:
            return {"id": "re_123"}

    def fake_post(url: str, **kwargs: object) -> FakeResponse:
        captured["url"] = url
        captured.update(kwargs)
        return FakeResponse()

    monkeypatch.setattr("app.services.email.httpx.post", fake_post)
    provider = ResendProvider(api_key="re_key", sender="alerts@example.com", timeout_seconds=5)
    message = OutboundEmail(
        to="owner@example.com", subject="Reminder", text_body="T", html_body="<p>H</p>"
    )

    assert provider.send(message) == "re_123"
    assert str(captured["url"]).endswith("/emails")
    headers = captured["headers"]
    assert isinstance(headers, dict)
    assert headers["Authorization"] == "Bearer re_key"
    payload = captured["json"]
    assert isinstance(payload, dict)
    assert payload["to"] == ["owner@example.com"]
    assert payload["from"] == "alerts@example.com"
    assert payload["subject"] == "Reminder"
    assert captured["timeout"] == 5


def test_resend_provider_rejects_error_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class BadResponse:
        status_code = 422
        text = "invalid from address"

        def json(self) -> dict[str, str]:
            return {}

    monkeypatch.setattr(
        "app.services.email.httpx.post", lambda *args, **kwargs: BadResponse()
    )
    provider = ResendProvider(api_key="re_key", sender="bad@example.com")
    with pytest.raises(EmailDeliveryError, match="422"):
        provider.send(
            OutboundEmail(to="owner@example.com", subject="S", text_body="T", html_body="H")
        )


def _uuid_of_email_row(client: TestClient, token: object) -> object:
    import uuid

    return uuid.UUID(str(_email_row(client, token)["id"]))


def test_dispatch_scoped_to_one_organization(
    client: TestClient, db_session: Session
) -> None:
    """A manual scan must not send another tenant's queued email."""
    import uuid

    from app.services.notifications import scan_due_notifications

    def register(email: str, org: str) -> tuple[str, str, str]:
        reg = client.post(
            "/auth/register",
            json={
                "email": email,
                "password": "S3cure-passphrase",
                "organization_name": org,
            },
        )
        assert reg.status_code == 201
        token = reg.json()["access_token"]
        owner = client.get("/users/me", headers=_auth(token)).json()["id"]
        org_id = client.get("/orgs/me", headers=_auth(token)).json()["id"]
        return token, owner, org_id

    token_a, owner_a, org_a = register("scoped-a@example.com", "Scoped A")
    token_b, owner_b, _org_b = register("scoped-b@example.com", "Scoped B")
    _create_task(client, token_a, owner_a, due_days=1)
    _create_task(client, token_b, owner_b, due_days=1)

    # Both orgs get a due email row; only org A may be dispatched.
    scan_due_notifications(db_session)
    db_session.commit()

    provider = RecordingProvider()
    result = dispatch_pending_emails(
        db_session, provider=provider, organization_id=uuid.UUID(org_a)
    )
    db_session.commit()

    assert result.sent == 1
    assert [m.to for m in provider.messages] == ["scoped-a@example.com"]

    pending = db_session.scalars(
        select(Notification).where(
            Notification.channel == NotificationChannel.EMAIL,
            Notification.status == NotificationStatus.SCHEDULED,
        )
    ).all()
    assert len(pending) == 1
