"""Daily notification scan (Phase 26.1).

Runs in-process at 08:00 UTC. On Render's free tier the instance sleeps
when idle, so a missed run fires on the next wake only within the misfire
grace window; alerts otherwise catch up on the next scheduled run. This is
a documented free-tier limitation (C-5), not a bug. `POST /notifications/scan`
gives the demo a manual trigger.
"""
from __future__ import annotations

import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

logger = logging.getLogger(__name__)

_scheduler: BackgroundScheduler | None = None


def run_scan_once() -> int:
    """Open a session, run the scan + email dispatch, commit, return created rows."""
    from app.core.db import get_session_factory
    from app.services.email import dispatch_pending_emails
    from app.services.notifications import scan_due_notifications

    session = get_session_factory()()
    try:
        created = scan_due_notifications(session)
        session.flush()
        dispatched = dispatch_pending_emails(session)
        session.commit()
        logger.info(
            "notification scan created %d row(s); email sent=%d failed=%d skipped=%d",
            len(created),
            dispatched.sent,
            dispatched.failed,
            dispatched.skipped,
        )
        return len(created)
    except Exception:
        session.rollback()
        logger.exception("notification scan failed")
        raise
    finally:
        session.close()


def start_scheduler() -> BackgroundScheduler | None:
    """Start the singleton scheduler unless disabled (tests/dev opt-out)."""
    global _scheduler
    from app.core.config import get_settings

    if not get_settings().scheduler_enabled:
        logger.info("notification scheduler disabled by settings")
        return None
    if _scheduler is not None:
        return _scheduler

    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        run_scan_once,
        CronTrigger(hour=8, minute=0, timezone="UTC"),
        id="notification-scan",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=3600,
    )
    scheduler.start()
    _scheduler = scheduler
    logger.info("notification scheduler started (daily 08:00 UTC)")
    return scheduler


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
