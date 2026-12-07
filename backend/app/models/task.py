"""Task model (Phase 3.2; org scoping added in Phase 20).

`organization_id` is stored directly (not derived through `obligation_id`)
so standalone tasks and org-scoped filtering do not depend on the source
obligation surviving. Tasks created from an obligation are validated to be
in the same organization as that obligation's document.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import Date, DateTime, Enum, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.models.base import Base


class TaskStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    DONE = "done"


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (
        # One auto-generated successor per completed occurrence (Phase 29.2).
        UniqueConstraint("recurrence_parent_id", name="uq_tasks_recurrence_parent"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    obligation_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(), ForeignKey("obligations.id", ondelete="CASCADE"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(String, nullable=False, default="")
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)

    # Simple recurrence for v1 (TRD §4): "none" | "yearly" | "monthly" | "quarterly"
    recurrence_rule: Mapped[str | None] = mapped_column(String(31), nullable=True, default="none")

    # Phase 29: the occurrence this task was auto-generated from (self-FK).
    recurrence_parent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(),
        ForeignKey("tasks.id", ondelete="SET NULL", name="fk_tasks_recurrence_parent"),
        nullable=True,
    )

    # Alert lead time override (Phase 26.2): task → obligation type → user → global.
    lead_time_days: Mapped[int | None] = mapped_column(Integer, nullable=True)

    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    status: Mapped[TaskStatus] = mapped_column(
        Enum(TaskStatus, name="task_status", native_enum=False,
             values_callable=lambda e: [m.value for m in e]),
        nullable=False,
        default=TaskStatus.OPEN,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    obligation = relationship("Obligation", back_populates="tasks")
    evidence = relationship("EvidenceAttachment", back_populates="task", passive_deletes=True)
