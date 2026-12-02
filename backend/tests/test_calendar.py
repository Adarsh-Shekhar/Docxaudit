"""Calendar API tests (Phase 24.3): filtering, ordering, scoping, limits."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

ADMIN_EMAIL = "cal-admin@example.com"
MEMBER_EMAIL = "cal-member@example.com"


def _auth(token: object) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(name="calendar_setup")
def calendar_setup_fixture(client: TestClient) -> dict[str, object]:
    """Admin + member with tasks inside, outside, and without a due date."""
    reg = client.post(
        "/auth/register",
        json={
            "email": ADMIN_EMAIL,
            "password": "S3cure-passphrase",
            "organization_name": "Calendar Org",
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

    def add_task(title: str, due: str | None, owner: str) -> str:
        resp = client.post(
            "/tasks",
            headers=_auth(admin),
            json={"title": title, "due_date": due, "owner_id": owner},
        )
        assert resp.status_code == 201, resp.json()
        return resp.json()["id"]

    ids = {
        "january": add_task("January invoice", "2026-01-15", member_id),
        "february": add_task("February filing", "2026-02-10", admin_id),
        "no_due": add_task("No due date", None, admin_id),
        "december": add_task("December renewal", "2026-12-20", admin_id),
    }
    return {"admin": admin, "member": member, "ids": ids, "member_id": member_id}


def test_range_filtering_and_event_fields(
    calendar_setup: dict[str, object], client: TestClient
) -> None:
    response = client.get(
        "/calendar",
        headers=_auth(calendar_setup["admin"]),
        params={"from": "2026-01-01", "to": "2026-01-31"},
    )
    assert response.status_code == 200
    events = response.json()
    assert [event["id"] for event in events] == [calendar_setup["ids"]["january"]]

    event = events[0]
    assert event["title"] == "January invoice"
    assert event["due_date"] == "2026-01-15"
    assert event["status"] == "open"
    assert event["owner_email"] == MEMBER_EMAIL
    assert event["obligation_type"] is None
    assert event["document_id"] is None
    assert event["document_filename"] is None


def test_range_boundaries_are_inclusive_and_sorted(
    calendar_setup: dict[str, object], client: TestClient
) -> None:
    response = client.get(
        "/calendar",
        headers=_auth(calendar_setup["admin"]),
        params={"from": "2026-01-15", "to": "2026-02-10"},
    )
    assert response.status_code == 200
    assert [event["title"] for event in response.json()] == ["January invoice", "February filing"]


def test_members_can_read_the_calendar(
    calendar_setup: dict[str, object], client: TestClient
) -> None:
    response = client.get(
        "/calendar",
        headers=_auth(calendar_setup["member"]),
        params={"from": "2026-12-01", "to": "2026-12-31"},
    )
    assert response.status_code == 200
    assert [event["title"] for event in response.json()] == ["December renewal"]


def test_range_validation(calendar_setup: dict[str, object], client: TestClient) -> None:
    inverted = client.get(
        "/calendar",
        headers=_auth(calendar_setup["admin"]),
        params={"from": "2026-02-01", "to": "2026-01-01"},
    )
    assert inverted.status_code == 422

    too_wide = client.get(
        "/calendar",
        headers=_auth(calendar_setup["admin"]),
        params={"from": "2026-01-01", "to": "2026-04-02"},
    )
    assert too_wide.status_code == 422

    # Exactly 90 days is allowed.
    boundary = client.get(
        "/calendar",
        headers=_auth(calendar_setup["admin"]),
        params={"from": "2026-01-01", "to": "2026-04-01"},
    )
    assert boundary.status_code == 200


def test_org_scoping_and_empty_range(
    calendar_setup: dict[str, object], client: TestClient
) -> None:
    rival = client.post(
        "/auth/register",
        json={
            "email": "rival-cal@example.com",
            "password": "S3cure-passphrase",
            "organization_name": "Rival",
        },
    ).json()["access_token"]

    rival_view = client.get(
        "/calendar",
        headers=_auth(rival),
        params={"from": "2026-03-01", "to": "2026-03-31"},
    )
    assert rival_view.status_code == 200
    assert rival_view.json() == []

    empty = client.get(
        "/calendar",
        headers=_auth(calendar_setup["admin"]),
        params={"from": "2026-06-01", "to": "2026-06-30"},
    )
    assert empty.status_code == 200
    assert empty.json() == []
