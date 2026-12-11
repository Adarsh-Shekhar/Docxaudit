"""Hardening tests (Phase 30.7): error envelope, validation sanitization,
auth throttling, refresh rotation, health, CORS, and the security checklist.

These are the written, repeatable form of the Phase 30.3 checklist. The
route-audit test is the "automated grep": it walks every API route and proves
it depends on `get_current_user` unless explicitly public.
"""
from __future__ import annotations

import re
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.middleware.cors import CORSMiddleware
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from jose import jwt
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.core.deps import get_current_user
from app.core.rate_limit import reset_rate_limits
from app.core.security import hash_password
from app.main import create_app

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[2]
PUBLIC_PATHS = {
    "/auth/register",
    "/auth/login",
    "/auth/refresh",
    "/health",
}

ADMIN_EMAIL = "hardening-admin@example.com"
PASSWORD = "S3cure-passphrase"


def _auth(token: object) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _register(client: TestClient) -> dict[str, str]:
    response = client.post(
        "/auth/register",
        json={
            "email": ADMIN_EMAIL,
            "password": PASSWORD,
            "organization_name": "Hardening Org",
        },
    )
    assert response.status_code == 201, response.json()
    return response.json()


def _iter_api_routes(routes: list[object]) -> Iterator[APIRoute]:
    """Flatten included routers: some FastAPI versions wrap them."""
    for route in routes:
        if isinstance(route, APIRoute):
            yield route
            continue
        nested = getattr(route, "routes", None)
        if nested is None:
            original = getattr(route, "original_router", None)
            nested = getattr(original, "routes", None)
        if nested is not None:
            yield from _iter_api_routes(list(nested))


def _has_dependency(route: APIRoute, target: object) -> bool:
    stack = list(route.dependant.dependencies)
    seen: set[int] = set()
    while stack:
        dependency = stack.pop()
        if id(dependency) in seen:
            continue
        seen.add(id(dependency))
        if dependency.call is target:
            return True
        stack.extend(dependency.dependencies)
    return False


# ── 30.1 error envelope ──────────────────────────────────────────────────────


def test_error_envelope_on_auth_404_and_405(client: TestClient) -> None:
    unauthenticated = client.get("/tasks")
    assert unauthenticated.status_code == 401
    assert unauthenticated.json() == {
        "detail": "Not authenticated",
        "code": "unauthorized",
    }

    missing = client.get("/definitely-not-a-route")
    assert missing.status_code == 404
    assert missing.json()["code"] == "not_found"
    assert "Traceback" not in missing.text

    wrong_method = client.delete("/health")
    assert wrong_method.status_code == 405
    assert wrong_method.json()["code"] == "method_not_allowed"


def test_conflict_and_forbidden_use_the_envelope(client: TestClient) -> None:
    tokens = _register(client)
    duplicate = client.post(
        "/auth/register",
        json={
            "email": ADMIN_EMAIL,
            "password": PASSWORD,
            "organization_name": "Hardening Org",
        },
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "conflict"

    member = client.post(
        "/users",
        headers=_auth(tokens["access_token"]),
        json={"email": "member-hardening@example.com", "password": PASSWORD},
    )
    assert member.status_code == 201, member.json()
    login = client.post(
        "/auth/login",
        json={"email": "member-hardening@example.com", "password": PASSWORD},
    )
    assert login.status_code == 200
    forbidden = client.post(
        "/tasks",
        headers=_auth(login.json()["access_token"]),
        json={
            "title": "Members cannot create tasks",
            "due_date": "2027-01-01",
            "owner_id": member.json()["id"],
        },
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["code"] == "forbidden"


def test_validation_errors_are_422_and_do_not_echo_input(client: TestClient) -> None:
    response = client.post(
        "/auth/register",
        json={
            "email": "not-an-email",
            "password": "shortpw",
            "organization_name": "X",
        },
    )
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_error"
    assert isinstance(body["detail"], str)
    assert "shortpw" not in response.text
    for error in body["errors"]:
        assert set(error) == {"loc", "msg", "type"}


# ── 30.3 + 30.4 auth hardening ──────────────────────────────────────────────


def test_auth_rate_limit_returns_429(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "auth_rate_limit_per_minute", 3)
    reset_rate_limits()

    for _ in range(3):
        attempt = client.post(
            "/auth/login",
            json={"email": "nobody@example.com", "password": "Wrong-passphrase"},
        )
        assert attempt.status_code == 401

    blocked = client.post(
        "/auth/login",
        json={"email": "nobody@example.com", "password": "Wrong-passphrase"},
    )
    assert blocked.status_code == 429
    assert blocked.json()["code"] == "rate_limited"
    assert blocked.headers["Retry-After"] == "60"


def test_auth_rate_limit_keys_on_forwarded_client(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Behind the platform proxy every request shares one socket peer, so the
    limiter must bucket by the forwarded client instead."""
    settings = get_settings()
    monkeypatch.setattr(settings, "auth_rate_limit_per_minute", 2)
    reset_rate_limits()

    def attempt(ip: str) -> int:
        return client.post(
            "/auth/login",
            headers={"X-Forwarded-For": ip},
            json={"email": "nobody@example.com", "password": "Wrong-passphrase"},
        ).status_code

    assert attempt("198.51.100.1") == 401
    assert attempt("198.51.100.1") == 401
    assert attempt("198.51.100.1") == 429
    # A different client behind the same proxy is not caught by that bucket.
    assert attempt("198.51.100.2") == 401


def test_refresh_rotation_retires_the_presented_token(client: TestClient) -> None:
    tokens = _register(client)
    first = client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert first.status_code == 200
    rotated = first.json()
    assert rotated["refresh_token"]
    assert rotated["refresh_token"] != tokens["refresh_token"]

    # Replaying the old token must fail...
    replay = client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert replay.status_code == 401
    assert replay.json()["code"] == "unauthorized"

    # ...while the rotated token continues the chain and its access token works.
    second = client.post("/auth/refresh", json={"refresh_token": rotated["refresh_token"]})
    assert second.status_code == 200
    me = client.get("/users/me", headers=_auth(second.json()["access_token"]))
    assert me.status_code == 200


def test_expired_access_token_is_unauthorized(client: TestClient) -> None:
    settings = get_settings()
    expired = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "type": "access",
            "iat": datetime.now(UTC) - timedelta(hours=2),
            "exp": datetime.now(UTC) - timedelta(hours=1),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    response = client.get("/users/me", headers=_auth(expired))
    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


def test_password_hashing_uses_adequate_bcrypt_cost() -> None:
    hashed = hash_password("A-hardening-passphrase")
    assert re.match(r"^\$2[aby]\$12\$", hashed)


# ── 30.6 health ─────────────────────────────────────────────────────────────


def test_health_checks_database(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_health_degrades_when_database_is_unreachable(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _broken_factory() -> None:
        raise SQLAlchemyError("database unavailable")

    monkeypatch.setattr("app.main.get_session_factory", _broken_factory)
    response = client.get("/health")
    assert response.status_code == 503
    body = response.json()
    assert body["code"] == "service_unavailable"
    assert body["database"] == "down"
    assert "Traceback" not in response.text


# ── 30.3 security checklist as executable evidence ──────────────────────────


def test_every_protected_route_requires_current_user() -> None:
    app = create_app()
    checked = 0
    for route in _iter_api_routes(list(app.routes)):
        if route.path in PUBLIC_PATHS:
            continue
        checked += 1
        assert _has_dependency(route, get_current_user), route.path
    # Guard against the test silently matching nothing.
    assert checked >= 20


def test_cors_is_restricted_to_the_configured_origin() -> None:
    app = create_app()
    configured = [
        entry for entry in app.user_middleware if entry.cls is CORSMiddleware
    ]
    assert configured
    options = configured[0].kwargs
    assert options["allow_origins"] == [get_settings().frontend_origin]
    assert "*" not in options["allow_origins"]


def test_no_raw_sql_or_string_interpolated_queries() -> None:
    patterns = (
        re.compile(r"execute\(\s*f[\"']"),
        re.compile(r"from sqlalchemy import [^\n]*\btext\b"),
    )
    offenders = [
        path
        for path in (BACKEND_DIR / "app").rglob("*.py")
        if any(pattern.search(path.read_text(encoding="utf-8")) for pattern in patterns)
    ]
    assert offenders == []


def test_env_example_complete_and_no_live_secrets_tracked() -> None:
    gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert ".env" in gitignore

    example = (REPO_ROOT / ".env.example").read_text(encoding="utf-8")
    for key in (
        "DATABASE_URL",
        "JWT_SECRET_KEY",
        "FRONTEND_ORIGIN",
        "GROQ_API_KEY",
        "RESEND_API_KEY",
        "EMAIL_PROVIDER",
        "SCHEDULER_ENABLED",
        "RECURRENCE_AUTO_CREATE",
        "AUTH_RATE_LIMIT_PER_MINUTE",
        "AUTH_RATE_LIMIT_WINDOW_SECONDS",
    ):
        assert re.search(rf"^{key}=", example, re.MULTILINE), key

    live_secret = re.compile(
        r"(?<![A-Za-z0-9])(?:re|gsk|sk)-[A-Za-z0-9]{20,}"
    )
    scanned = [REPO_ROOT / ".env.example", *sorted((BACKEND_DIR / "app").rglob("*.py"))]
    for path in scanned:
        assert not live_secret.search(path.read_text(encoding="utf-8")), path
