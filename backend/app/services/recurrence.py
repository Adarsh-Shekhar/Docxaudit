"""Recurrence arithmetic and auto-regeneration (Phase 29).

Rules are the v1 string convention already stored on tasks: `none`, `yearly`,
`quarterly`, `monthly`. Dates are calendar dates, so month-end clamps instead
of rolling over (31 Jan + 1 month → 28/29 Feb; 29 Feb + 1 year → 28 Feb).

When `RECURRENCE_AUTO_CREATE` is on (the PRD default assumption), completing a
recurring task creates the next open occurrence in the same organization. The
`recurrence_parent_id` unique constraint makes that idempotent: reopening and
closing the parent again cannot duplicate the successor.
"""
from __future__ import annotations

from calendar import monthrange
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.task import Task, TaskStatus
from app.models.user import User
from app.services.audit import log_action

RECURRENCE_RULES = frozenset({"none", "yearly", "quarterly", "monthly"})


def _add_months(value: date, months: int) -> date:
    """Shift by whole months, clamping the day to the target month's length."""
    month_index = value.year * 12 + (value.month - 1) + months
    year, month_zero = divmod(month_index, 12)
    month = month_zero + 1
    day = min(value.day, monthrange(year, month)[1])
    return date(year, month, day)


def next_occurrence(due_date: date, rule: str | None) -> date | None:
    """Return the next due date for a rule, or `None` for non-recurring."""
    if rule == "yearly":
        return _add_months(due_date, 12)
    if rule == "quarterly":
        return _add_months(due_date, 3)
    if rule == "monthly":
        return _add_months(due_date, 1)
    return None


def create_next_occurrence(
    db: Session, *, actor: User, task: Task
) -> Task | None:
    """Create the successor for a completed recurring task (29.2).

    Returns the new task, or `None` when the task is not recurring, has no due
    date to advance from, auto-generation is disabled, or the successor
    already exists.
    """
    rule = task.recurrence_rule or "none"
    if rule == "none" or task.due_date is None:
        return None
    if not get_settings().recurrence_auto_create:
        return None

    next_due = next_occurrence(task.due_date, rule)
    if next_due is None:
        return None

    existing = db.execute(
        select(Task.id).where(Task.recurrence_parent_id == task.id)
    ).first()
    if existing is not None:
        return None

    successor = Task(
        organization_id=task.organization_id,
        obligation_id=task.obligation_id,
        title=task.title,
        description=task.description,
        due_date=next_due,
        recurrence_rule=rule,
        lead_time_days=task.lead_time_days,
        owner_id=task.owner_id,
        status=TaskStatus.OPEN,
        recurrence_parent_id=task.id,
    )
    db.add(successor)
    db.flush()

    log_action(
        db,
        organization_id=task.organization_id,
        actor_id=actor.id,
        entity_type="task",
        entity_id=successor.id,
        action="task.recurred",
        details={
            "recurrence_of": str(task.id),
            "recurrence_rule": rule,
            "due_date": next_due.isoformat(),
        },
    )
    return successor
