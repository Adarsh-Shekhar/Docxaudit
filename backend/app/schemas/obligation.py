"""Obligation schemas (Phase 19.1)."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ObligationResponse(BaseModel):
    """A verified obligation with its citation and source-document pointer.

    Obligations are created only by human clause decisions (R-2), so every
    row here is already verified; `citation_*` and `extracted_clause_id`
    let the UI jump back to the highlighted source span (R-5).
    """

    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    document_id: uuid.UUID
    document_filename: str
    extracted_clause_id: uuid.UUID | None
    obligation_type: str
    description: str
    citation_page: int | None
    citation_offset_start: int
    citation_offset_end: int
    verified_at: datetime
    created_at: datetime
