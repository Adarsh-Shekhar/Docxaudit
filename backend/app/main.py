"""FastAPI application factory (Phase 2.4).

Routers are added here; endpoints must stay org-scoped via `deps.py`.
"""
from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.core.db import get_engine, get_session_factory
from app.core.errors import install_error_handlers


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    # Fail fast if the DB is unreachable at startup (Phase 2.4).
    get_engine()
    # Daily notification scan (Phase 26.1); disabled in tests via settings.
    from app.services.scheduler import start_scheduler, stop_scheduler

    start_scheduler()
    try:
        yield
    finally:
        stop_scheduler()


def create_app() -> FastAPI:
    settings = get_settings()
    app_: FastAPI = FastAPI(
        title="Plain-Language Obligation Tracker",
        version="0.1.0",
        lifespan=lifespan,
    )
    # Phase 30.1: every error leaves as {"detail", "code"} — no traces.
    install_error_handlers(app_)
    app_.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    from app.api import (
        auth,
        calendar,
        clauses,
        documents,
        evidence,
        notifications,
        obligations,
        orgs,
        tasks,
    )

    app_.include_router(auth.router)
    app_.include_router(orgs.router)
    app_.include_router(orgs.users_router)
    app_.include_router(documents.router)
    app_.include_router(clauses.router)
    app_.include_router(obligations.router)
    app_.include_router(tasks.router)
    app_.include_router(evidence.router)
    app_.include_router(calendar.router)
    app_.include_router(notifications.router)

    @app_.get("/health", tags=["ops"])
    def health() -> Any:
        """Liveness + database reachability (Phase 30.6)."""
        try:
            with get_session_factory()() as session:
                session.execute(select(1)).scalar_one()
        except SQLAlchemyError:
            return JSONResponse(
                status_code=503,
                content={
                    "status": "degraded",
                    "database": "down",
                    "detail": "Database unavailable",
                    "code": "service_unavailable",
                },
            )
        return {"status": "ok", "database": "ok"}

    return app_


app = create_app()
