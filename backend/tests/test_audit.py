"""Audit trail tests (Phase 23.4): per-task timeline contents and scoping.

The timeline is expected to survive evidence deletion, so the evidence rows
are matched through `details.task_id` rather than the live attachment table.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tests.fixtures.make_fixtures import build_synthetic_pdf_bytes

ADMIN_EMAIL = "audit-admin@example.com"
MEMBER_EMAIL = "audit-member@example.com"


def _auth(token: object) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(name="audit_setup")
def audit_setup_fixture(client: TestClient) -> dict[str, object]:
    """Admin + member in one org with a task owned by the member."""
    reg = client.post(
        "/auth/register",
        json={
            "email": ADMIN_EMAIL,
            "password": "S3cure-passphrase",
            "organization_name": "Audit Org",
        },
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

    task = client.post(
        "/tasks",
        headers=_auth(admin),
        json={"title": "Renewal notice", "owner_id": member_id},
    )
    assert task.status_code == 201

    return {
        "admin": admin,
        "member": member,
        "member_id": member_id,
        "task_id": task.json()["id"],
    }


def test_task_timeline_records_mutations_and_evidence(
    audit_setup: dict[str, object], client: TestClient
) -> None:
    task_id = audit_setup["task_id"]

    uploaded = client.post(
        f"/tasks/{task_id}/evidence",
        headers=_auth(audit_setup["admin"]),
        files={"file": ("receipt.txt", b"paid in full", "text/plain")},
    )
    assert uploaded.status_code == 201

    transitioned = client.patch(
        f"/tasks/{task_id}", headers=_auth(audit_setup["admin"]), json={"status": "done"}
    )
    assert transitioned.status_code == 200

    assert (
        client.delete(
            f"/evidence/{uploaded.json()['id']}", headers=_auth(audit_setup["admin"])
        ).status_code
        == 204
    )

    response = client.get(f"/tasks/{task_id}/audit", headers=_auth(audit_setup["admin"]))
    assert response.status_code == 200
    events = response.json()

    # Newest first: delete → status change → upload → create.
    assert [event["action"] for event in events] == [
        "evidence.deleted",
        "task.updated",
        "evidence.uploaded",
        "task.created",
    ]
    assert {event["actor_email"] for event in events} == {ADMIN_EMAIL}

    created = events[-1]
    assert created["entity_type"] == "task"
    assert created["details"]["title"] == "Renewal notice"
    assert created["details"]["owner_id"] == audit_setup["member_id"]

    updated = events[1]
    assert updated["details"]["changes"]["status"] == {"from": "open", "to": "done"}

    deleted = events[0]
    assert deleted["details"]["filename"] == "receipt.txt"
    assert deleted["details"]["task_id"] == task_id


def test_members_can_read_the_timeline(
    audit_setup: dict[str, object], client: TestClient
) -> None:
    response = client.get(f"/tasks/{audit_setup['task_id']}/audit", headers=_auth(audit_setup["member"]))
    assert response.status_code == 200
    assert [event["action"] for event in response.json()] == ["task.created"]


def test_timeline_is_org_scoped(audit_setup: dict[str, object], client: TestClient) -> None:
    rival = client.post(
        "/auth/register",
        json={
            "email": "rival-audit@example.com",
            "password": "S3cure-passphrase",
            "organization_name": "Rival",
        },
    ).json()["access_token"]

    assert (
        client.get(f"/tasks/{audit_setup['task_id']}/audit", headers=_auth(rival)).status_code == 404
    )


def test_document_upload_is_audited(audit_setup: dict[str, object], client: TestClient) -> None:
    uploaded = client.post(
        "/documents",
        headers=_auth(audit_setup["admin"]),
        files={"file": ("contract.pdf", build_synthetic_pdf_bytes(), "application/pdf")},
    )
    assert uploaded.status_code == 201

    feed = client.get("/orgs/me/audit", headers=_auth(audit_setup["admin"])).json()
    assert any(
        entry["action"] == "document.uploaded" and entry["entity_id"] == uploaded.json()["id"]
        for entry in feed
    )
