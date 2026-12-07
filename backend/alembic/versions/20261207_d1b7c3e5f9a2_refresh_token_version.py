"""add user refresh token version

Phase 30.3 rotates refresh tokens: the `rv` claim must equal the stored
counter, and a successful refresh increments it so the presented token (and
any older copy) can never be replayed.

Revision ID: d1b7c3e5f9a2
Revises: c4f9a2b6d8e1
Create Date: 2026-12-07 09:00:00.000000+00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'd1b7c3e5f9a2'
down_revision: str | None = 'c4f9a2b6d8e1'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table('users') as batch_op:
        batch_op.add_column(
            sa.Column(
                'refresh_token_version',
                sa.Integer(),
                nullable=False,
                server_default='0',
            )
        )


def downgrade() -> None:
    with op.batch_alter_table('users') as batch_op:
        batch_op.drop_column('refresh_token_version')
