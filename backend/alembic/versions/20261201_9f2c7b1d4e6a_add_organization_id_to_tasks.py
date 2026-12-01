"""add organization_id to tasks

Tasks get their own org scope (Phase 20) so standalone tasks and filters do
not depend on the source obligation. Existing rows (none before Phase 20)
are backfilled through obligation -> document.

Revision ID: 9f2c7b1d4e6a
Revises: 1483c40a4b8d
Create Date: 2026-12-01 10:00:00.000000+00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = '9f2c7b1d4e6a'
down_revision: str | None = '1483c40a4b8d'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table('tasks') as batch_op:
        batch_op.add_column(sa.Column('organization_id', sa.Uuid(), nullable=True))
        batch_op.create_index('ix_tasks_organization_id', ['organization_id'])

    # Backfill from the source obligation's document. Tasks only exist from
    # Phase 20 onward, so this is normally a no-op.
    op.execute(
        """
        UPDATE tasks
        SET organization_id = (
            SELECT documents.organization_id
            FROM obligations
            JOIN documents ON documents.id = obligations.document_id
            WHERE obligations.id = tasks.obligation_id
        )
        WHERE organization_id IS NULL
        """
    )

    with op.batch_alter_table('tasks') as batch_op:
        batch_op.alter_column('organization_id', existing_type=sa.Uuid(), nullable=False)
        batch_op.create_foreign_key(
            'fk_tasks_organization_id',
            'organizations',
            ['organization_id'],
            ['id'],
            ondelete='CASCADE',
        )


def downgrade() -> None:
    with op.batch_alter_table('tasks') as batch_op:
        batch_op.drop_constraint('fk_tasks_organization_id', type_='foreignkey')
        batch_op.drop_index('ix_tasks_organization_id')
        batch_op.drop_column('organization_id')
