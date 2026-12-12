"""Obligations API (Phase 19.1) — verified obligations, org-scoped and
read-only.

Obligations come into existence ONLY through human clause decisions
(`PATCH /clauses/{id}`, R-2); this module never writes. Task conversion is
Phase 21.

Date-range semantics (documented): `verified_from` / `verified_to` are
calendar dates (YYYY-MM-DD, UTC), inclusive on both ends.
"""
from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select

from app.core.deps import CurrentUser, DbSession
from app.models.document import Document
from app.models.obligation import Obligation
from app.schemas.obligation import ObligationResponse

router = APIRouter(prefix="/obligations", tags=["obligations"])

ObligationTypeQuery = Literal[
    "renewal", "termination_notice", "payment_trigger", "evidence_compliance", "other"
]

_MAX_LIMIT = 500


def _to_response(obligation: Obligation, filename: str) -> ObligationResponse:
    return ObligationResponse(
        id=obligation.id,
        document_id=obligation.document_id,
        document_filename=filename,
        extracted_clause_id=obligation.extracted_clause_id,
        obligation_type=obligation.obligation_type.value,
        description=obligation.description,
        citation_page=obligation.citation_page,
        citation_offset_start=obligation.citation_offset_start,
        citation_offset_end=obligation.citation_offset_end,
        verified_at=obligation.verified_at,
        created_at=obligation.created_at,
    )


@router.get("", response_model=list[ObligationResponse])
def list_obligations(
    user: CurrentUser,
    db: DbSession,
    document_id: uuid.UUID | None = None,
    obligation_type: ObligationTypeQuery | None = None,
    verified_from: date | None = None,
    verified_to: date | None = None,
    limit: Annotated[int, Query(ge=1, le=_MAX_LIMIT)] = 200,
) -> list[ObligationResponse]:
    """The org's verified obligations, newest verification first.

    Filters: source document, obligation type, and verification-date range.
    Org scoping happens on the joined document row — obligations have no
    organization_id of their own (single source of truth).
    """
    if verified_from is not None and verified_to is not None and verified_from > verified_to:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="verified_from must not be after verified_to",
        )

    stmt = (
        select(Obligation, Document.filename)
        .join(Document, Document.id == Obligation.document_id)
        .where(Document.organization_id == user.organization_id)
        .order_by(Obligation.verified_at.desc(), Obligation.created_at.desc())
        .limit(limit)
    )
    if document_id is not None:
        stmt = stmt.where(Obligation.document_id == document_id)
    if obligation_type is not None:
        stmt = stmt.where(Obligation.obligation_type == obligation_type)
    if verified_from is not None:
        stmt = stmt.where(
            Obligation.verified_at >= datetime.combine(verified_from, time.min, tzinfo=UTC)
        )
    if verified_to is not None:
        # Inclusive end date → exclusive next-midnight bound (documented UTC).
        stmt = stmt.where(
            Obligation.verified_at
            < datetime.combine(verified_to + timedelta(days=1), time.min, tzinfo=UTC)
        )

    rows = db.execute(stmt).all()
    return [_to_response(obligation, filename) for obligation, filename in rows]


@router.get("/{obligation_id}", response_model=ObligationResponse)
def get_obligation(obligation_id: uuid.UUID, user: CurrentUser, db: DbSession) -> ObligationResponse:
    """One obligation with citation and source-document pointer (404 across orgs)."""
    row = db.execute(
        select(Obligation, Document.filename)
        .join(Document, Document.id == Obligation.document_id)
        .where(Obligation.id == obligation_id, Document.organization_id == user.organization_id)
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Obligation not found")
    obligation, filename = row
    return _to_response(obligation, filename)
