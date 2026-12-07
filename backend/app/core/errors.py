"""Consistent error envelope for every API failure (Phase 30.1).

Every error response is JSON of the shape `{"detail": <string|object>,
"code": <machine-readable string>}`; validation failures additionally list
sanitized field errors. Stack traces, SQL, and document/contract text never
reach the client (R-3, rules Part B).

`detail` stays a string wherever possible so the frontend's `errorMessage`
helper keeps working unchanged.
"""
from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)

#: Status code → stable machine code. Explicit per-status mapping beats
#: stringifying the status line and keeps frontend branching predictable.
STATUS_CODES: dict[int, str] = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    413: "payload_too_large",
    415: "unsupported_media_type",
    422: "validation_error",
    429: "rate_limited",
    500: "internal_error",
    503: "service_unavailable",
}


def error_code(status_code: int) -> str:
    """Return the stable code for a status, falling back to `http_error`."""
    return STATUS_CODES.get(status_code, "http_error")


def _sanitize_validation_errors(errors: Sequence[Any]) -> list[dict[str, Any]]:
    """Drop `input`/`ctx` so submitted values (e.g. passwords) never echo back."""
    cleaned: list[dict[str, Any]] = []
    for error in errors:
        if not isinstance(error, dict):
            continue
        cleaned.append(
            {
                "loc": list(error.get("loc", ())),
                "msg": str(error.get("msg", "Invalid value")),
                "type": str(error.get("type", "value_error")),
            }
        )
    return cleaned


def install_error_handlers(app: FastAPI) -> None:
    """Register handlers for HTTP, validation, and unexpected errors."""

    @app.exception_handler(StarletteHTTPException)
    async def _http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        # `request` is part of the handler signature even when unused.
        del request
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail, "code": error_code(exc.status_code)},
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_exception(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        del request
        errors = _sanitize_validation_errors(exc.errors())
        detail = errors[0]["msg"] if errors else "Invalid request"
        return JSONResponse(
            status_code=422,
            content={"detail": detail, "code": "validation_error", "errors": errors},
        )

    @app.exception_handler(Exception)
    async def _unhandled_exception(request: Request, exc: Exception) -> JSONResponse:
        # Log server-side only; the client gets a generic message (no trace).
        logger.exception(
            "unhandled error on %s %s", request.method, request.url.path
        )
        del exc
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error", "code": "internal_error"},
        )
