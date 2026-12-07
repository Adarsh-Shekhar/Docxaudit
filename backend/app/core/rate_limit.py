"""In-memory rate limiting for auth endpoints (Phase 30.4).

A sliding-window counter keyed by `(route, client IP)` slows credential
stuffing and registration spam. This is deliberately process-local: with
multiple workers each process keeps its own window, which is acceptable for
the free-tier single-instance deployment documented in the TRD. Durable
limits would need Redis and are a documented stretch goal.

Limits come from settings (`AUTH_RATE_LIMIT_PER_MINUTE`,
`AUTH_RATE_LIMIT_WINDOW_SECONDS`); a limit <= 0 disables throttling for
local tooling.
"""
from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable

from fastapi import HTTPException, Request, status

from app.core.config import get_settings


class SlidingWindowLimiter:
    """Thread-safe per-key sliding window; stores only recent timestamps."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def hit(
        self, key: str, *, limit: int, window_seconds: float, now: float | None = None
    ) -> bool:
        """Record a hit; return False when the window is already full."""
        current = time.monotonic() if now is None else now
        cutoff = current - window_seconds
        with self._lock:
            bucket = self._hits.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                return False
            bucket.append(current)
            return True

    def reset(self) -> None:
        """Clear every window (tests)."""
        with self._lock:
            self._hits.clear()


_limiter = SlidingWindowLimiter()


def reset_rate_limits() -> None:
    """Clear the process-wide limiter; used between tests."""
    _limiter.reset()


def rate_limit(scope: str) -> Callable[[Request], None]:
    """Build a FastAPI dependency for one auth route (distinct buckets)."""

    def _dependency(request: Request) -> None:
        settings = get_settings()
        limit = settings.auth_rate_limit_per_minute
        if limit <= 0:
            return
        client = request.client.host if request.client is not None else "unknown"
        window = max(1, settings.auth_rate_limit_window_seconds)
        if not _limiter.hit(
            f"{scope}:{client}", limit=limit, window_seconds=window
        ):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many attempts. Please try again shortly.",
                headers={"Retry-After": str(window)},
            )

    return _dependency
