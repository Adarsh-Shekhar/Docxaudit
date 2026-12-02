"""Evidence schemas (Phase 22).

Limits are intentionally tighter than contract uploads: proof of completion
is usually a receipt, signed page, or screenshot, not a 25 MB contract.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

SUPPORTED_EVIDENCE_MIME = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "image/png",
    "image/jpeg",
    "text/plain",
}
MAX_EVIDENCE_BYTES = 10 * 1024 * 1024  # 10 MB


class EvidenceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    task_id: uuid.UUID
    filename: str
    mime_type: str
    size_bytes: int
    uploaded_by: uuid.UUID
    uploaded_by_email: str
    uploaded_at: datetime


class EvidenceContentResponse(BaseModel):
    """Base64 JSON for v1, mirroring `GET /documents/{id}/content`."""

    model_config = ConfigDict(extra="forbid")

    filename: str
    mime_type: str
    size_bytes: int
    content_base64: str
