"""add task recurrence parent

Phase 29 auto-generates the next occurrence when a recurring task is marked
done. `recurrence_parent_id` points at the completed occurrence; the unique
constraint makes regeneration idempotent if the parent is reopened and closed
again.

Revision ID: c4f9a2b6d8e1
Revises: b3e8f1a2c4d5
Create Date: 2026-12-06 12:00:00.000000+00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'c4f9a2b6d8e1'
down_revision: str | None = 'b3e8f1a2c4d5'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table('tasks') as batch_op:
        batch_op.add_column(
            sa.Column('recurrence_parent_id', sa.Uuid(), nullable=True)
        )
        batch_op.create_foreign_key(
            'fk_tasks_recurrence_parent',
            'tasks',
            ['recurrence_parent_id'],
            ['id'],
            ondelete='SET NULL',
        )
        batch_op.create_unique_constraint(
            'uq_tasks_recurrence_parent',
            ['recurrence_parent_id'],
        )


def downgrade() -> None:
    with op.batch_alter_table('tasks') as batch_op:
        batch_op.drop_constraint('uq_tasks_recurrence_parent', type_='unique')
        batch_op.drop_constraint('fk_tasks_recurrence_parent', type_='foreignkey')
        batch_op.drop_column('recurrence_parent_id')
