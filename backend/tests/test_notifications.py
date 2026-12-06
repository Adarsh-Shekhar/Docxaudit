"""Notification tests (Phase 26.6): scan window, idempotency, lead-time
resolution, read/snooze/dismiss, preferences, and org scoping."""
from __future__ import annotations

import uuid
from collections.abc import Generator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models.notification import Notification, NotificationChannel, NotificationStatus
from app.models.task import Task
from app.models.user import User
from app.services.notifications import resolve_lead_time_days, scan_due_notifications

ADMIN_EMAIL = "notify-admin@example.com"
MEMBER_EMAIL = "notify-member@example.com"


def _auth(token: object) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _in_days(days: int) -> str:
    return (datetime.now(UTC).date() + timedelta(days=days)).isoformat()


@pytest.fixture(name="db_session")
def db_session_fixture(db_engine) -> Generator[Session, None, None]:
    factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    session = factory()
    yield session
    session.close()


@pytest.fixture(name="notify_setup")
def notify_setup_fixture(client: TestClient) -> dict[str, object]:
    reg = client.post(
        "/auth/register",
        json={
            "email": ADMIN_EMAIL,
            "password": "S3cure-passphrase",
            "organization_name": "Notify Org",
        },
    )
    assert reg.status_code == 201
    admin = reg.json()["access_token"]
    admin_id = client.get("/users/me", headers=_auth(admin)).json()["id"]

    created = client.post(
        "/users", headers=_auth(admin), json={"email": MEMBER_EMAIL, "password": "TempPass123"}
    )
    assert created.status_code == 201
    member_id = created.json()["id"]
    member = client.post(
        "/auth/login", json={"email": MEMBER_EMAIL, "password": "TempPass123"}
    ).json()["access_token"]

    return {
        "admin": admin,
        "member": member,
        "admin_id": admin_id,
        "member_id": member_id,
    }


def _create_task(
    client: TestClient, token: object, owner_id: str, due: str | None, **extra: object
) -> dict[str, object]:
    payload = {"title": f"Task due {due}", "due_date": due, "owner_id": owner_id, **extra}
    response = client.post("/tasks", headers=_auth(token), json=payload)
    assert response.status_code == 201, response.json()
    return response.json()


def test_scan_creates_both_channels_once(
    notify_setup: dict[str, object], client: TestClient, db_session: Session
) -> None:
    task = _create_task(client, notify_setup["admin"], str(notify_setup["admin_id"]), _in_days(3))
    now = datetime.now(UTC)

    created = scan_due_notifications(db_session, now=now)
    db_session.commit()

    assert len(created) == 2
    rows = db_session.scalars(select(Notification).where(Notification.task_id == uuid.UUID(task["id"]))).all()
    by_channel = {row.channel: row for row in rows}
    assert set(by_channel) == {NotificationChannel.IN_APP, NotificationChannel.EMAIL}
    assert by_channel[NotificationChannel.IN_APP].status == NotificationStatus.SENT
    assert by_channel[NotificationChannel.IN_APP].sent_at is not None
    assert by_channel[NotificationChannel.EMAIL].status == NotificationStatus.SCHEDULED
    assert by_channel[NotificationChannel.EMAIL].sent_at is None
    assert all(row.lead_time_days == 7 for row in rows)

    # Idempotent: a second scan creates nothing.
    assert scan_due_notifications(db_session, now=now) == []

    listed = client.get("/notifications", headers=_auth(notify_setup["admin"]))
    assert listed.status_code == 200
    assert len(listed.json()) == 2
    assert {item["channel"] for item in listed.json()} == {"email", "in_app"}


def test_scan_skips_tasks_outside_the_alert_window(
    notify_setup: dict[str, object], client: TestClient, db_session: Session
) -> None:
    _create_task(client, notify_setup["admin"], str(notify_setup["admin_id"]), _in_days(30))
    assert scan_due_notifications(db_session) == []


def test_lead_time_resolution_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(
        settings,
        "notification_lead_days_by_type",
        {"renewal": 30},
    )
    monkeypatch.setattr(settings, "notification_default_lead_time_days", 7)

    org_id = uuid.uuid4()
    owner = User(
        organization_id=org_id,
        email="owner@example.com",
        password_hash="x",
        notification_lead_time_days=5,
    )
    base = {"organization_id": org_id, "owner_id": owner.id, "title": "t"}

    override = Task(lead_time_days=2, **base)
    assert resolve_lead_time_days(override, None, owner, settings) == 2

    from app.models.extracted_clause import ObligationType

    typed = Task(lead_time_days=None, **base)
    assert resolve_lead_time_days(typed, ObligationType.RENEWAL, owner, settings) == 30

    # No type default for "other" → user preference → global.
    assert resolve_lead_time_days(typed, ObligationType.OTHER, owner, settings) == 5
    owner.notification_lead_time_days = None
    assert resolve_lead_time_days(typed, ObligationType.OTHER, owner, settings) == 7


def test_task_lead_time_validation_and_update(
    notify_setup: dict[str, object], client: TestClient
) -> None:
    response = client.post(
        "/tasks",
        headers=_auth(notify_setup["admin"]),
        json={
            "title": "Custom lead",
            "due_date": _in_days(10),
            "owner_id": notify_setup["admin_id"],
            "lead_time_days": 3,
        },
    )
    assert response.status_code == 201
    assert response.json()["lead_time_days"] == 3

    task_id = response.json()["id"]
    updated = client.patch(
        f"/tasks/{task_id}", headers=_auth(notify_setup["admin"]), json={"lead_time_days": 5}
    )
    assert updated.status_code == 200
    assert updated.json()["lead_time_days"] == 5

    cleared = client.patch(
        f"/tasks/{task_id}", headers=_auth(notify_setup["admin"]), json={"lead_time_days": None}
    )
    assert cleared.status_code == 200
    assert cleared.json()["lead_time_days"] is None

    invalid = client.post(
        "/tasks",
        headers=_auth(notify_setup["admin"]),
        json={
            "title": "Bad lead",
            "owner_id": notify_setup["admin_id"],
            "lead_time_days": 0,
        },
    )
    assert invalid.status_code == 422


def test_read_snooze_and_dismiss(
    notify_setup: dict[str, object], client: TestClient
) -> None:
    _create_task(client, notify_setup["admin"], str(notify_setup["admin_id"]), _in_days(2))
    scan = client.post("/notifications/scan", headers=_auth(notify_setup["admin"]))
    assert scan.status_code == 200
    assert scan.json()["created"] == 2

    # Idempotent manual scan.
    assert client.post("/notifications/scan", headers=_auth(notify_setup["admin"])).json()["created"] == 0

    items = client.get("/notifications", headers=_auth(notify_setup["admin"])).json()
    in_app = next(item for item in items if item["channel"] == "in_app")
    email = next(item for item in items if item["channel"] == "email")

    # Phase 28: the notification centre filters by channel.
    assert [
        item["channel"]
        for item in client.get(
            "/notifications", headers=_auth(notify_setup["admin"]), params={"channel": "in_app"}
        ).json()
    ] == ["in_app"]
    assert [
        item["channel"]
        for item in client.get(
            "/notifications", headers=_auth(notify_setup["admin"]), params={"channel": "email"}
        ).json()
    ] == ["email"]

    read = client.patch(
        f"/notifications/{in_app['id']}/read", headers=_auth(notify_setup["admin"])
    )
    assert read.status_code == 200
    assert read.json()["read_at"] is not None

    unread = client.get(
        "/notifications", headers=_auth(notify_setup["admin"]), params={"read": "false"}
    ).json()
    assert [item["channel"] for item in unread] == ["email"]
    read_only = client.get(
        "/notifications", headers=_auth(notify_setup["admin"]), params={"read": "true"}
    ).json()
    assert [item["channel"] for item in read_only] == ["in_app"]

    snoozed = client.post(
        f"/notifications/{in_app['id']}/snooze",
        headers=_auth(notify_setup["admin"]),
        json={"days": 3},
    )
    assert snoozed.status_code == 200
    assert snoozed.json()["snoozed_until"] is not None
    visible = client.get("/notifications", headers=_auth(notify_setup["admin"])).json()
    assert all(item["id"] != in_app["id"] for item in visible)
    with_snoozed = client.get(
        "/notifications", headers=_auth(notify_setup["admin"]), params={"include_snoozed": "true"}
    ).json()
    assert any(item["id"] == in_app["id"] for item in with_snoozed)

    dismissed = client.post(
        f"/notifications/{email['id']}/dismiss", headers=_auth(notify_setup["admin"])
    )
    assert dismissed.status_code == 200
    assert dismissed.json()["dismissed"] is True
    assert dismissed.json()["status"] == "dismissed"

    visible = client.get("/notifications", headers=_auth(notify_setup["admin"])).json()
    assert all(item["id"] != email["id"] for item in visible)
    assert (
        client.post(
            f"/notifications/{email['id']}/snooze",
            headers=_auth(notify_setup["admin"]),
            json={"days": 1},
        ).status_code
        == 409
    )


def test_preferences_control_channels_and_are_audited(
    notify_setup: dict[str, object], client: TestClient
) -> None:
    response = client.patch(
        "/notifications/preferences",
        headers=_auth(notify_setup["admin"]),
        json={"email_enabled": False, "lead_time_days": 3},
    )
    assert response.status_code == 200
    assert response.json() == {
        "lead_time_days": 3,
        "email_enabled": False,
        "in_app_enabled": True,
    }

    # Due in 3 days with the user's 3-day lead → in-app only.
    _create_task(client, notify_setup["admin"], str(notify_setup["admin_id"]), _in_days(3))
    scan = client.post("/notifications/scan", headers=_auth(notify_setup["admin"]))
    assert scan.json()["created"] == 1

    items = client.get("/notifications", headers=_auth(notify_setup["admin"])).json()
    assert [item["channel"] for item in items] == ["in_app"]
    assert items[0]["lead_time_days"] == 3

    feed = client.get("/orgs/me/audit", headers=_auth(notify_setup["admin"])).json()
    assert any(entry["action"] == "notification.preferences_updated" for entry in feed)

    cleared = client.patch(
        "/notifications/preferences",
        headers=_auth(notify_setup["admin"]),
        json={"lead_time_days": None},
    )
    assert cleared.status_code == 200
    assert cleared.json()["lead_time_days"] is None

    empty = client.patch(
        "/notifications/preferences", headers=_auth(notify_setup["admin"]), json={}
    )
    assert empty.status_code == 422


def test_all_channels_can_be_disabled(
    notify_setup: dict[str, object], client: TestClient
) -> None:
    client.patch(
        "/notifications/preferences",
        headers=_auth(notify_setup["admin"]),
        json={"email_enabled": False, "in_app_enabled": False},
    )
    _create_task(client, notify_setup["admin"], str(notify_setup["admin_id"]), _in_days(1))
    assert client.post("/notifications/scan", headers=_auth(notify_setup["admin"])).json()["created"] == 0


def test_members_are_read_only_and_org_scoped(
    notify_setup: dict[str, object], client: TestClient
) -> None:
    _create_task(client, notify_setup["admin"], str(notify_setup["member_id"]), _in_days(2))
    assert client.post("/notifications/scan", headers=_auth(notify_setup["admin"])).json()["created"] == 2

    # Members see the org's notifications but cannot trigger a scan.
    member_items = client.get("/notifications", headers=_auth(notify_setup["member"])).json()
    assert len(member_items) == 2
    assert (
        client.post("/notifications/scan", headers=_auth(notify_setup["member"])).status_code
        == 403
    )

    rival = client.post(
        "/auth/register",
        json={
            "email": "rival-notify@example.com",
            "password": "S3cure-passphrase",
            "organization_name": "Rival",
        },
    ).json()["access_token"]

    assert client.get("/notifications", headers=_auth(rival)).json() == []
    assert (
        client.patch(
            f"/notifications/{member_items[0]['id']}/read", headers=_auth(rival)
        ).status_code
        == 404
    )
    assert client.post("/notifications/scan", headers=_auth(rival)).json()["created"] == 0
