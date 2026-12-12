"""Obligations API tests (Phase 19.3): org scoping, filters, and citations."""
from __future__ import annotations

import uuid
from collections.abc import Generator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from tests.fixtures.make_fixtures import build_synthetic_pdf_bytes
from tests.mock_llm import mock_provider

ADMIN_EMAIL = "ob-admin@example.com"
MEMBER_EMAIL = "ob-member@example.com"


@pytest.fixture(name="db_session")
def db_session_fixture(db_engine) -> Generator[Session, None, None]:
    factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    session = factory()
    yield session
    session.close()


def _auth(token: object) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(name="obligation_setup")
def obligation_setup_fixture(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> dict[str, object]:
    """Org with a completed extraction and at least one accepted obligation."""
    monkeypatch.setattr("app.pipeline.graph._resolve_provider", lambda explicit=None: mock_provider())

    reg = client.post(
        "/auth/register",
        json={"email": ADMIN_EMAIL, "password": "S3cure-passphrase", "organization_name": "Oblig Org"},
    )
    assert reg.status_code == 201
    admin = reg.json()["access_token"]

    member_signup = client.post(
        "/users",
        headers=_auth(admin),
        json={"email": MEMBER_EMAIL, "password": "TempPass123"},
    )
    assert member_signup.status_code in (200, 201)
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
    listed = client.get(f"/documents/{doc['id']}/clauses", headers=_auth(admin))
    assert listed.status_code == 200
    clauses = listed.json()["clauses"]
    assert len(clauses) >= 1

    # Decide every clause so obligations == clauses. The first is accepted as
    # extracted; subsequent ones are edited into other obligation types where
    # available so type filtering has more than one bucket to prove.
    other_types = ["payment_trigger", "termination_notice"]
    for index, clause in enumerate(clauses):
        if index == 0:
            payload: dict[str, str] = {"action": "accept"}
        elif index - 1 < len(other_types):
            payload = {"action": "edit", "obligation_type": other_types[index - 1]}
        else:
            payload = {"action": "accept"}
        decision = client.patch(f"/clauses/{clause['id']}", headers=_auth(admin), json=payload)
        assert decision.status_code == 200, decision.json()

    obligations = client.get("/obligations", headers=_auth(admin)).json()
    assert len(obligations) == len(clauses)

    return {
        "admin": admin,
        "member": member,
        "doc_id": doc["id"],
        "clauses": clauses,
        "obligations": obligations,
    }


def test_list_returns_org_obligations_with_citation(
    obligation_setup: dict[str, object], client: TestClient
) -> None:
    obligations = obligation_setup["obligations"]
    clauses = {c["id"]: c for c in obligation_setup["clauses"]}  # type: ignore[union-attr]

    resp = client.get("/obligations", headers=_auth(obligation_setup["admin"]))
    assert resp.status_code == 200
    payload = resp.json()
    assert len(payload) == len(obligations)  # type: ignore[arg-type]

    for obligation in payload:
        assert set(obligation) >= {
            "id",
            "document_id",
            "document_filename",
            "extracted_clause_id",
            "obligation_type",
            "description",
            "citation_page",
            "citation_offset_start",
            "citation_offset_end",
            "verified_at",
            "created_at",
        }
        assert obligation["document_filename"] == "contract.pdf"
        assert obligation["document_id"] == obligation_setup["doc_id"]

        # Citation must match its source clause exactly (R-5).
        clause = clauses[obligation["extracted_clause_id"]]
        assert obligation["citation_page"] == clause["page_number"]
        assert obligation["citation_offset_start"] <= obligation["citation_offset_end"]
        assert obligation["description"]

    # Members may read (FR-5.1) but clearly only their own org's rows.
    assert client.get("/obligations", headers=_auth(obligation_setup["member"])).status_code == 200


def test_get_one_obligation_includes_source_link(
    obligation_setup: dict[str, object], client: TestClient
) -> None:
    target = obligation_setup["obligations"][0]  # type: ignore[index]
    resp = client.get(f"/obligations/{target['id']}", headers=_auth(obligation_setup["member"]))
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["id"] == target["id"]
    assert payload["extracted_clause_id"] == target["extracted_clause_id"]
    assert payload["document_id"] == obligation_setup["doc_id"]


def test_filters_by_document_type_and_date(
    obligation_setup: dict[str, object], client: TestClient
) -> None:
    admin = obligation_setup["admin"]
    doc_id = obligation_setup["doc_id"]
    all_rows = client.get("/obligations", headers=_auth(admin)).json()

    # Document filter: the known document matches everything; a random id none.
    same_doc = client.get(f"/obligations?document_id={doc_id}", headers=_auth(admin)).json()
    assert len(same_doc) == len(all_rows)
    other_doc = client.get(f"/obligations?document_id={uuid.uuid4()}", headers=_auth(admin)).json()
    assert other_doc == []

    # Type filter: counts agree with the unfiltered split, and rows are typed.
    for obligation_type in ("renewal", "payment_trigger", "termination_notice"):
        filtered = client.get(
            f"/obligations?obligation_type={obligation_type}", headers=_auth(admin)
        ).json()
        expected = [row for row in all_rows if row["obligation_type"] == obligation_type]
        assert len(filtered) == len(expected)
        assert all(row["obligation_type"] == obligation_type for row in filtered)

    # Date range: today (UTC) includes everything just verified; adjacent
    # ranges exclude it (inclusive-end semantics).
    today = datetime.now(UTC).date()
    in_today = client.get(
        f"/obligations?verified_from={today.isoformat()}&verified_to={today.isoformat()}",
        headers=_auth(admin),
    ).json()
    assert len(in_today) == len(all_rows)

    future = client.get(
        f"/obligations?verified_from={(today + timedelta(days=1)).isoformat()}",
        headers=_auth(admin),
    )
    assert future.json() == []

    past = client.get(
        f"/obligations?verified_to={(today - timedelta(days=1)).isoformat()}",
        headers=_auth(admin),
    )
    assert past.json() == []

    # Inverted range is a validation error, not a silent empty list.
    inverted = client.get(
        f"/obligations?verified_from={today.isoformat()}&verified_to={(today - timedelta(days=2)).isoformat()}",
        headers=_auth(admin),
    )
    assert inverted.status_code == 422


def test_cross_org_isolation(obligation_setup: dict[str, object], client: TestClient) -> None:
    other = client.post(
        "/auth/register",
        json={"email": "rival-ob@example.com", "password": "S3cure-passphrase", "organization_name": "Rival"},
    ).json()["access_token"]

    assert client.get("/obligations", headers=_auth(other)).json() == []

    target = obligation_setup["obligations"][0]  # type: ignore[index]
    assert client.get(f"/obligations/{target['id']}", headers=_auth(other)).status_code == 404
    # Foreign document filter also yields nothing (no existence leak).
    assert (
        client.get(f"/obligations?document_id={obligation_setup['doc_id']}", headers=_auth(other)).json()
        == []
    )


def test_unknown_obligation_is_404(obligation_setup: dict[str, object], client: TestClient) -> None:
    resp = client.get(f"/obligations/{uuid.uuid4()}", headers=_auth(obligation_setup["admin"]))
    assert resp.status_code == 404


def test_date_filter_bounds_are_utc_midnight(
    obligation_setup: dict[str, object], client: TestClient, db_session: Session
) -> None:
    """Inclusive day bounds must be UTC midnight, matching `verified_at`."""
    from app.models.obligation import Obligation

    target = obligation_setup["obligations"][0]  # type: ignore[index]
    row = db_session.get(Obligation, uuid.UUID(str(target["id"])))
    assert row is not None
    row.verified_at = datetime(2026, 12, 11, 0, 0, tzinfo=UTC)
    db_session.commit()

    resp = client.get(
        "/obligations?verified_from=2026-12-11&verified_to=2026-12-11",
        headers=_auth(obligation_setup["admin"]),
    )
    assert resp.status_code == 200
    assert str(target["id"]) in {item["id"] for item in resp.json()}
