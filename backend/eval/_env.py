"""Eval-only environment defaults.

The harness imports pipeline modules that read `app.core.config.Settings`,
which fail-fast without `DATABASE_URL`/`JWT_SECRET_KEY`. Evaluation never
touches a database, so local placeholders are enough; importing this module
before the pipeline keeps `python -m eval.run_eval` a one-liner.
"""
from __future__ import annotations

import os

os.environ.setdefault("DATABASE_URL", "sqlite:///./eval_only.db")
os.environ.setdefault("JWT_SECRET_KEY", "eval-only-secret-not-for-production")
