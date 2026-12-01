"""Tasks API tests (Phase 20.6): creation from obligations, ownership,
status transitions, filters, audit entries, and cross-org isolation."""
from __future__ import annotations

import uuid
from collections.abc import Generator
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models.audit_log import AuditLog
from tests.fixtures.make_fixtures import build_synthetic_pdf_bytes
from tests.mock_llm import mock_provider

ADMIN_EMAIL = "task-admin@example.com"
MEMBER_EMAIL = "task-member@example.com"


@pytest.fixture(name="db_session")
def db_session_fixture(db_engine) -> Generator[Session, None, None]:
    factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    session = factory()
    yield session
    session.close()


def _auth(token: object) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(name="task_setup")
def task_setup_fixture(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> dict[str, object]:
    """Org with an admin, a member, and one verified obligation."""
    monkeypatch.setattr(
        "app.pipeline.graph._resolve_provider", lambda explicit=None: mock_provider()
    )

    reg = client.post(
        "/auth/register",
        json={"email": ADMIN_EMAIL, "password": "S3cure-passphrase", "organization_name": "Task Org"},
    )
    assert reg.status_code == 201
    admin = reg.json()["access_token"]

    created = client.post(
        "/users", headers=_auth(admin), json={"email": MEMBER_EMAIL, "password": "TempPass123"}
    )
    assert created.status_code == 201
    member_id = created.json()["id"]
    member = client.post(
        "/auth/login", json={"email": MEMBER_EMAIL, "password": "TempPass123"}
    ).json()["access_token"]

    up = client.post(
        "/documents",
        headers=_auth(admin),
        files={"file": ("contract.pdf", build_synthetic_pdf_bytes(), "application/pdf")},
    )
    assert up.status_code == 201
    doc = up.json()
    assert client.post(f"/documents/{doc['id']}/extract", headers=_auth(admin)).status_code == 202

    clauses = client.get(f"/documents/{doc['id']}/clauses", headers=_auth(admin)).json()["clauses"]
    assert clauses
    decided = client.patch(
        f"/clauses/{clauses[0]['id']}", headers=_auth(admin), json={"action": "accept"}
    )
    assert decided.status_code == 200

    obligations = client.get("/obligations", headers=_auth(admin)).json()
    assert len(obligations) == 1

    return {
        "admin": admin,
        "member": member,
        "member_id": member_id,
        "doc_id": doc["id"],
        "obligation": obligations[0],
    }


def _audit_rows(db: Session, action: str) -> list[AuditLog]:
    return list(
        db.scalars(select(AuditLog).where(AuditLog.action == action).order_by(AuditLog.timestamp))
    )


def _create(
    client: TestClient,
    setup: dict[str, object],
    **overrides: object,
) -> dict[str, object]:
    payload: dict[str, object] = {
        "obligation_id": setup["obligation"]["id"],  # type: ignore[index]
        "owner_id": setup["member_id"],
    }
    payload.update(overrides)
    resp = client.post("/tasks", headers=_auth(setup["admin"]), json=payload)
    assert resp.status_code == 201, resp.json()
    return resp.json()


def test_create_from_obligation_derives_title_and_source(
    task_setup: dict[str, object], client: TestClient, db_session: Session
) -> None:
    task = _create(client, task_setup, due_date=(date.today() + timedelta(days=30)).isoformat())

    obligation = task_setup["obligation"]
    assert task["obligation_id"] == obligation["id"]
    assert task["title"] == obligation["description"][:255]
    assert task["description"] == obligation["description"]
    assert task["document_id"] == task_setup["doc_id"]
    assert task["document_filename"] == "contract.pdf"
    assert task["owner_id"] == task_setup["member_id"]
    assert task["owner_email"] == MEMBER_EMAIL
    assert task["status"] == "open"
    assert task["recurrence_rule"] == "none"
    assert task["is_overdue"] is False

    # Creation is auditable (FR-3.4).
    created = _audit_rows(db_session, "task.created")
    assert len(created) == 1
    assert created[0].entity_id == uuid.UUID(str(task["id"]))
    assert created[0].details["owner_id"] == task_setup["member_id"]


def test_standalone_task_needs_a_title(task_setup: dict[str, object], client: TestClient) -> None:
    no_title = client.post(
        "/tasks", headers=_auth(task_setup["admin"]), json={"owner_id": task_setup["member_id"]}
    )
    assert no_title.status_code == 422
    assert "title is required" in no_title.json()["detail"]

    standalone = client.post(
        "/tasks",
        headers=_auth(task_setup["admin"]),
        json={
            "title": "Renew office lease",
            "owner_id": task_setup["member_id"],
            "recurrence_rule": "yearly",
        },
    )
    assert standalone.status_code == 201
    body = standalone.json()
    assert body["obligation_id"] is None
    assert body["document_id"] is None
    assert body["description"] == ""
    assert body["recurrence_rule"] == "yearly"


def test_recurrence_is_constrained(task_setup: dict[str, object], client: TestClient) -> None:
    resp = client.post(
        "/tasks",
        headers=_auth(task_setup["admin"]),
        json={
            "title": "Bad recurrence",
            "owner_id": task_setup["member_id"],
            "recurrence_rule": "weekly",
        },
    )
    assert resp.status_code == 422


def test_owner_must_be_in_same_org(task_setup: dict[str, object], client: TestClient) -> None:
    stranger = client.post(
        "/tasks",
        headers=_auth(task_setup["admin"]),
        json={"obligation_id": task_setup["obligation"]["id"], "owner_id": str(uuid.uuid4())},  # type: ignore[index]
    )
    assert stranger.status_code == 422
    assert "same organization" not in stranger.json()["detail"]  # no existence leak either way
    assert "your organization" in stranger.json()["detail"]


def test_status_transitions_are_validated(
    task_setup: dict[str, object], client: TestClient
) -> None:
    task = _create(client, task_setup)
    task_id = task["id"]

    transitions = client.get(
        f"/tasks/{task_id}/transitions", headers=_auth(task_setup["member"])
    )
    assert transitions.json() == ["done", "in_progress"]

    started = client.patch(
        f"/tasks/{task_id}", headers=_auth(task_setup["admin"]), json={"status": "in_progress"}
    )
    assert started.status_code == 200
    assert started.json()["status"] == "in_progress"

    done = client.patch(
        f"/tasks/{task_id}", headers=_auth(task_setup["admin"]), json={"status": "done"}
    )
    assert done.status_code == 200
    assert done.json()["status"] == "done"

    # Same status is a conflict, not a silent no-op.
    again = client.patch(
        f"/tasks/{task_id}", headers=_auth(task_setup["admin"]), json={"status": "done"}
    )
    assert again.status_code == 409

    # done -> in_progress is rejected; reopen to open first.
    back = client.patch(
        f"/tasks/{task_id}", headers=_auth(task_setup["admin"]), json={"status": "in_progress"}
    )
    assert back.status_code == 409

    reopened = client.patch(
        f"/tasks/{task_id}", headers=_auth(task_setup["admin"]), json={"status": "open"}
    )
    assert reopened.status_code == 200
    assert reopened.json()["status"] == "open"


def test_filters_by_status_owner_due_and_document(
    task_setup: dict[str, object], client: TestClient
) -> None:
    today = date.today()
    overdue = _create(
        client, task_setup, due_date=(today - timedelta(days=2)).isoformat(), title="Overdue"
    )
    soon = _create(
        client, task_setup, due_date=(today + timedelta(days=5)).isoformat(), title="Soon"
    )
    later = _create(client, task_setup, due_date=(today + timedelta(days=60)).isoformat(), title="Later")

    assert overdue["is_overdue"] is True
    assert soon["is_overdue"] is False

    all_tasks = client.get("/tasks", headers=_auth(task_setup["admin"])).json()
    assert len(all_tasks) == 3
    # Soonest due first.
    assert [t["title"] for t in all_tasks] == ["Overdue", "Soon", "Later"]

    by_document = client.get(
        f"/tasks?document_id={task_setup['doc_id']}", headers=_auth(task_setup["admin"])
    ).json()
    assert len(by_document) == 3

    by_due = client.get(
        f"/tasks?due_from={(today + timedelta(days=1)).isoformat()}"
        f"&due_to={(today + timedelta(days=30)).isoformat()}",
        headers=_auth(task_setup["admin"]),
    ).json()
    assert [t["title"] for t in by_due] == ["Soon"]

    # Status filter: mark one done and confirm it leaves the open filter.
    client.patch(f"/tasks/{later['id']}", headers=_auth(task_setup["admin"]), json={"status": "done"})
    open_tasks = client.get("/tasks?status=open", headers=_auth(task_setup["admin"])).json()
    assert sorted(t["title"] for t in open_tasks) == ["Overdue", "Soon"]
    done_tasks = client.get("/tasks?status=done", headers=_auth(task_setup["admin"])).json()
    assert [t["title"] for t in done_tasks] == ["Later"]

    # Owner filter (the only member is the owner of all three).
    by_owner = client.get(
        f"/tasks?owner_id={task_setup['member_id']}", headers=_auth(task_setup["admin"])
    ).json()
    assert len(by_owner) == 3

    inverted = client.get(
        f"/tasks?due_from={(today + timedelta(days=5)).isoformat()}"
        f"&due_to={(today - timedelta(days=5)).isoformat()}",
        headers=_auth(task_setup["admin"]),
    )
    assert inverted.status_code == 422


def test_update_fields_write_audit_details(
    task_setup: dict[str, object], client: TestClient, db_session: Session
) -> None:
    task = _create(client, task_setup)
    resp = client.patch(
        f"/tasks/{task['id']}",
        headers=_auth(task_setup["admin"]),
        json={
            "title": "Renewal notice",
            "due_date": (date.today() - timedelta(days=1)).isoformat(),
            "recurrence_rule": "yearly",
        },
    )
    assert resp.status_code == 200
    updated = resp.json()
    assert updated["title"] == "Renewal notice"
    assert updated["recurrence_rule"] == "yearly"
    assert updated["is_overdue"] is True  # past due allowed but flagged

    audit = _audit_rows(db_session, "task.updated")
    entry = next(e for e in audit if e.entity_id == uuid.UUID(str(task["id"])))
    changes = entry.details["changes"]
    assert changes["title"] == {"from": task["title"], "to": "Renewal notice"}
    assert changes["recurrence_rule"] == {"from": "none", "to": "yearly"}

    # Empty PATCH is rejected rather than logged as a no-op.
    empty = client.patch(f"/tasks/{task['id']}", headers=_auth(task_setup["admin"]), json={})
    assert empty.status_code == 422

    # Member is read-only (FR-5.1).
    member_patch = client.patch(
        f"/tasks/{task['id']}", headers=_auth(task_setup["member"]), json={"title": "Nope"}
    )
    assert member_patch.status_code == 403


def test_cross_org_isolation(task_setup: dict[str, object], client: TestClient) -> None:
    task = _create(client, task_setup)

    rival = client.post(
        "/auth/register",
        json={"email": "rival-task@example.com", "password": "S3cure-passphrase", "organization_name": "Rival"},
    ).json()["access_token"]

    assert client.get("/tasks", headers=_auth(rival)).json() == []
    assert client.get(f"/tasks/{task['id']}", headers=_auth(rival)).status_code == 404
    assert (
        client.patch(
            f"/tasks/{task['id']}", headers=_auth(rival), json={"title": "stolen"}
        ).status_code
        == 404
    )
    # Cannot create a task pointed at another org's obligation.
    foreign = client.post(
        "/tasks",
        headers=_auth(rival),
        json={"obligation_id": task_setup["obligation"]["id"], "owner_id": str(uuid.uuid4())},  # type: ignore[index]
        # Rival has no members at all, so owner validation fires first; use
        # the rival's own admin id to isolate the obligation check.
    )
    assert foreign.status_code in (404, 422)

    rival_me = client.get("/users/me", headers=_auth(rival)).json()
    foreign_obligation = client.post(
        "/tasks",
        headers=_auth(rival),
        json={"obligation_id": task_setup["obligation"]["id"], "owner_id": rival_me["id"]},  # type: ignore[index]
    )
    assert foreign_obligation.status_code == 404
    assert foreign_obligation.json()["detail"] == "Obligation not found"


def test_evidence_endpoint_is_a_phase_22_stub(
    task_setup: dict[str, object], client: TestClient
) -> None:
    task = _create(client, task_setup)
    resp = client.post(f"/tasks/{task['id']}/evidence", headers=_auth(task_setup["admin"]))
    assert resp.status_code == 501
    assert "Phase 22" in resp.json()["detail"]
