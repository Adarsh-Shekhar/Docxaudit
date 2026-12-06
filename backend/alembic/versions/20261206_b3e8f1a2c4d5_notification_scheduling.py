"""notification scheduling fields

Phase 26 adds per-task lead-time overrides, per-user notification
preferences, and snooze/dismiss state. The unique constraint makes the
daily scan idempotent for a given task/channel/lead/scheduled time.

Revision ID: b3e8f1a2c4d5
Revises: 7c1d2e3f4a5b
Create Date: 2026-12-06 09:00:00.000000+00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'b3e8f1a2c4d5'
down_revision: str | None = '7c1d2e3f4a5b'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table('tasks') as batch_op:
        batch_op.add_column(sa.Column('lead_time_days', sa.Integer(), nullable=True))

    with op.batch_alter_table('users') as batch_op:
        batch_op.add_column(sa.Column('notification_lead_time_days', sa.Integer(), nullable=True))
        batch_op.add_column(
            sa.Column('notification_email_enabled', sa.Boolean(), nullable=False,
                      server_default=sa.true())
        )
        batch_op.add_column(
            sa.Column('notification_in_app_enabled', sa.Boolean(), nullable=False,
                      server_default=sa.true())
        )

    with op.batch_alter_table('notifications') as batch_op:
        batch_op.add_column(sa.Column('snoozed_until', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(
            sa.Column('dismissed', sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.create_unique_constraint(
            'uq_notifications_task_channel_scheduled',
            ['task_id', 'channel', 'lead_time_days', 'scheduled_for'],
        )


def downgrade() -> None:
    with op.batch_alter_table('notifications') as batch_op:
        batch_op.drop_constraint('uq_notifications_task_channel_scheduled', type_='unique')
        batch_op.drop_column('dismissed')
        batch_op.drop_column('snoozed_until')

    with op.batch_alter_table('users') as batch_op:
        batch_op.drop_column('notification_in_app_enabled')
        batch_op.drop_column('notification_email_enabled')
        batch_op.drop_column('notification_lead_time_days')

    with op.batch_alter_table('tasks') as batch_op:
        batch_op.drop_column('lead_time_days')
