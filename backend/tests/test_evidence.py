"""Evidence API tests (Phase 22.6): upload/list/download/delete, access
scoping, limits, audit entries, and the storage-path convention."""
from __future__ import annotations

import base64
import uuid
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models.audit_log import AuditLog
from app.models.evidence_attachment import EvidenceAttachment

ADMIN_EMAIL = "ev-admin@example.com"
MEMBER_EMAIL = "ev-member@example.com"


@pytest.fixture(name="db_session")
def db_session_fixture(db_engine) -> Generator[Session, None, None]:
    factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    session = factory()
    yield session
    session.close()


def _auth(token: object) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(name="evidence_setup")
def evidence_setup_fixture(client: TestClient) -> dict[str, object]:
    """Admin + member in one org, plus a standalone task owned by the member."""
    reg = client.post(
        "/auth/register",
        json={"email": ADMIN_EMAIL, "password": "S3cure-passphrase", "organization_name": "Evidence Org"},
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


def _upload(
    client: TestClient,
    setup: dict[str, object],
    *,
    token: object | None = None,
    name: str = "receipt.txt",
    content: bytes = b"paid in full",
    content_type: str = "text/plain",
) -> dict[str, object]:
    resp = client.post(
        f"/tasks/{setup['task_id']}/evidence",
        headers=_auth(setup["admin"] if token is None else token),
        files={"file": (name, content, content_type)},
    )
    assert resp.status_code == 201, resp.json()
    return resp.json()


def test_upload_list_download_roundtrip(
    evidence_setup: dict[str, object], client: TestClient, db_session: Session
) -> None:
    evidence = _upload(client, evidence_setup)
    assert evidence["task_id"] == evidence_setup["task_id"]
    assert evidence["filename"] == "receipt.txt"
    assert evidence["mime_type"] == "text/plain"
    assert evidence["size_bytes"] == len(b"paid in full")
    assert evidence["uploaded_by_email"] == ADMIN_EMAIL

    listed = client.get(
        f"/tasks/{evidence_setup['task_id']}/evidence", headers=_auth(evidence_setup["admin"])
    )
    assert listed.status_code == 200
    assert [row["id"] for row in listed.json()] == [evidence["id"]]

    downloaded = client.get(f"/evidence/{evidence['id']}", headers=_auth(evidence_setup["admin"]))
    assert downloaded.status_code == 200
    payload = downloaded.json()
    assert base64.b64decode(payload["content_base64"]) == b"paid in full"
    assert payload["filename"] == "receipt.txt"

    # Storage path convention (Phase 22.5): org/evidence/task/attachment/name.
    row = db_session.get(EvidenceAttachment, uuid.UUID(str(evidence["id"])))
    assert row is not None
    org = client.get("/orgs/me", headers=_auth(evidence_setup["admin"])).json()
    assert row.storage_path == (
        f"{org['id']}/evidence/{evidence_setup['task_id']}/{evidence['id']}/receipt.txt"
    )


def test_members_may_upload_and_delete_their_own_but_not_others(
    evidence_setup: dict[str, object], client: TestClient, db_session: Session
) -> None:
    # FR-5.1: members attach evidence.
    member_upload = _upload(client, evidence_setup, token=evidence_setup["member"], name="photo.png", content=b"\x89PNG", content_type="image/png")
    assert member_upload["uploaded_by_email"] == MEMBER_EMAIL

    admin_upload = _upload(client, evidence_setup)

    # Member cannot delete the admin's file...
    forbidden = client.delete(
        f"/evidence/{admin_upload['id']}", headers=_auth(evidence_setup["member"])
    )
    assert forbidden.status_code == 403

    # ...but can delete their own.
    own = client.delete(
        f"/evidence/{member_upload['id']}", headers=_auth(evidence_setup["member"])
    )
    assert own.status_code == 204
    assert (
        client.get(f"/evidence/{member_upload['id']}", headers=_auth(evidence_setup["admin"])).status_code
        == 404
    )

    # Admin can delete anyone's (Phase 22.3).
    assert (
        client.delete(f"/evidence/{admin_upload['id']}", headers=_auth(evidence_setup["admin"])).status_code
        == 204
    )

    actions = [row.action for row in db_session.scalars(select(AuditLog)).all()]
    assert actions.count("evidence.uploaded") == 2
    assert actions.count("evidence.deleted") == 2


def test_upload_validation(
    evidence_setup: dict[str, object], client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    bad_type = client.post(
        f"/tasks/{evidence_setup['task_id']}/evidence",
        headers=_auth(evidence_setup["admin"]),
        files={"file": ("payload.exe", b"MZ", "application/x-msdownload")},
    )
    assert bad_type.status_code == 415

    empty = client.post(
        f"/tasks/{evidence_setup['task_id']}/evidence",
        headers=_auth(evidence_setup["admin"]),
        files={"file": ("empty.txt", b"", "text/plain")},
    )
    assert empty.status_code == 422

    # Shrink the cap so the test does not allocate 10 MB.
    monkeypatch.setattr("app.api.evidence.MAX_EVIDENCE_BYTES", 10)
    too_large = client.post(
        f"/tasks/{evidence_setup['task_id']}/evidence",
        headers=_auth(evidence_setup["admin"]),
        files={"file": ("big.txt", b"x" * 11, "text/plain")},
    )
    assert too_large.status_code == 413


def test_cross_org_access_is_404(evidence_setup: dict[str, object], client: TestClient) -> None:
    evidence = _upload(client, evidence_setup)

    rival = client.post(
        "/auth/register",
        json={"email": "rival-ev@example.com", "password": "S3cure-passphrase", "organization_name": "Rival"},
    ).json()["access_token"]

    assert client.get(f"/tasks/{evidence_setup['task_id']}/evidence", headers=_auth(rival)).status_code == 404
    assert client.get(f"/evidence/{evidence['id']}", headers=_auth(rival)).status_code == 404
    assert client.delete(f"/evidence/{evidence['id']}", headers=_auth(rival)).status_code == 404
    assert (
        client.post(
            f"/tasks/{evidence_setup['task_id']}/evidence",
            headers=_auth(rival),
            files={"file": ("x.txt", b"x", "text/plain")},
        ).status_code
        == 404
    )

    # The original uploader still sees it (nothing was deleted).
    assert (
        client.get(f"/evidence/{evidence['id']}", headers=_auth(evidence_setup["admin"])).status_code
        == 200
    )
