"""Recurrence tests (Phase 29.4): date arithmetic, auto-regeneration on
completion, the manual opt-out setting, idempotency, and the audit trail."""
from __future__ import annotations

import uuid
from collections.abc import Generator
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.models.task import Task
from app.services.recurrence import next_occurrence

ADMIN_EMAIL = "recurrence-admin@example.com"


def _auth(token: object) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(name="db_session")
def db_session_fixture(db_engine) -> Generator[Session, None, None]:
    factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    session = factory()
    yield session
    session.close()


@pytest.fixture(name="rec_setup")
def rec_setup_fixture(client: TestClient) -> dict[str, str]:
    reg = client.post(
        "/auth/register",
        json={
            "email": ADMIN_EMAIL,
            "password": "S3cure-passphrase",
            "organization_name": "Recurrence Org",
        },
    )
    assert reg.status_code == 201
    admin = reg.json()["access_token"]
    admin_id = client.get("/users/me", headers=_auth(admin)).json()["id"]
    return {"admin": admin, "admin_id": admin_id}


def _create_recurring(
    client: TestClient,
    setup: dict[str, str],
    *,
    due: str = "2026-06-15",
    rule: str = "yearly",
    title: str = "Renew insurance certificate",
) -> dict[str, object]:
    response = client.post(
        "/tasks",
        headers=_auth(setup["admin"]),
        json={
            "title": title,
            "due_date": due,
            "recurrence_rule": rule,
            "owner_id": setup["admin_id"],
        },
    )
    assert response.status_code == 201, response.json()
    return response.json()


def _complete(client: TestClient, setup: dict[str, str], task_id: str) -> None:
    response = client.patch(
        f"/tasks/{task_id}", headers=_auth(setup["admin"]), json={"status": "done"}
    )
    assert response.status_code == 200, response.json()


def _tasks(client: TestClient, setup: dict[str, str]) -> list[dict[str, object]]:
    response = client.get("/tasks", headers=_auth(setup["admin"]))
    assert response.status_code == 200
    return response.json()


@pytest.mark.parametrize(
    ("due", "rule", "expected"),
    [
        (date(2026, 6, 15), "yearly", date(2027, 6, 15)),
        (date(2024, 2, 29), "yearly", date(2025, 2, 28)),
        (date(2026, 1, 31), "monthly", date(2026, 2, 28)),
        (date(2026, 12, 31), "quarterly", date(2027, 3, 31)),
        (date(2026, 11, 30), "quarterly", date(2027, 2, 28)),
        (date(2026, 6, 15), "none", None),
        (date(2026, 6, 15), "weekly", None),
    ],
)
def test_next_occurrence_clamps_calendar_dates(
    due: date, rule: str, expected: date | None
) -> None:
    assert next_occurrence(due, rule) == expected


def test_completing_yearly_task_creates_next_occurrence(
    rec_setup: dict[str, str], client: TestClient, db_session: Session
) -> None:
    parent = _create_recurring(client, rec_setup)
    _complete(client, rec_setup, str(parent["id"]))

    tasks = _tasks(client, rec_setup)
    assert len(tasks) == 2
    parent_row = next(task for task in tasks if task["id"] == parent["id"])
    child = next(task for task in tasks if task["id"] != parent["id"])

    assert parent_row["status"] == "done"
    assert child["status"] == "open"
    assert child["due_date"] == "2027-06-15"
    assert child["recurrence_rule"] == "yearly"
    assert child["title"] == parent["title"]
    assert child["owner_id"] == parent["owner_id"]
    assert child["is_overdue"] is False

    stored = db_session.get(Task, uuid.UUID(str(child["id"])))
    assert stored is not None
    assert str(stored.recurrence_parent_id) == parent["id"]

    audit = client.get(f"/tasks/{child['id']}/audit", headers=_auth(rec_setup["admin"]))
    assert audit.status_code == 200
    assert any(entry["action"] == "task.recurred" for entry in audit.json())


def test_non_recurring_task_does_not_create_successor(
    rec_setup: dict[str, str], client: TestClient
) -> None:
    task = _create_recurring(client, rec_setup, rule="none")
    _complete(client, rec_setup, str(task["id"]))
    assert len(_tasks(client, rec_setup)) == 1


def test_recurring_task_without_due_date_does_not_regenerate(
    rec_setup: dict[str, str], client: TestClient
) -> None:
    response = client.post(
        "/tasks",
        headers=_auth(rec_setup["admin"]),
        json={
            "title": "Undated recurring task",
            "recurrence_rule": "yearly",
            "owner_id": rec_setup["admin_id"],
        },
    )
    assert response.status_code == 201
    _complete(client, rec_setup, str(response.json()["id"]))
    assert len(_tasks(client, rec_setup)) == 1


def test_auto_create_setting_can_be_disabled(
    rec_setup: dict[str, str], client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "recurrence_auto_create", False)
    task = _create_recurring(client, rec_setup)
    _complete(client, rec_setup, str(task["id"]))
    assert len(_tasks(client, rec_setup)) == 1


def test_reopening_and_recompleting_does_not_duplicate(
    rec_setup: dict[str, str], client: TestClient, db_session: Session
) -> None:
    parent = _create_recurring(client, rec_setup)
    _complete(client, rec_setup, str(parent["id"]))
    assert len(_tasks(client, rec_setup)) == 2

    # Reopen the parent and close it again: the unique parent link prevents a
    # second successor.
    reopened = client.patch(
        f"/tasks/{parent['id']}",
        headers=_auth(rec_setup["admin"]),
        json={"status": "open"},
    )
    assert reopened.status_code == 200
    _complete(client, rec_setup, str(parent["id"]))

    assert len(_tasks(client, rec_setup)) == 2
    parent_id = uuid.UUID(str(parent["id"]))
    children = db_session.scalars(
        select(Task).where(Task.recurrence_parent_id == parent_id)
    ).all()
    assert len(children) == 1
