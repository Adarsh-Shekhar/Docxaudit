"""add evidence file metadata

Phase 22 lists and downloads evidence without parsing storage paths, so the
sanitized filename, MIME type, and byte size are stored on the row.

Revision ID: 7c1d2e3f4a5b
Revises: 9f2c7b1d4e6a
Create Date: 2026-12-01 11:30:00.000000+00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = '7c1d2e3f4a5b'
down_revision: str | None = '9f2c7b1d4e6a'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Evidence had no write path before Phase 22, so the table is empty and
    # NOT NULL can be applied directly after adding the columns.
    with op.batch_alter_table('evidence_attachments') as batch_op:
        batch_op.add_column(sa.Column('filename', sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column('mime_type', sa.String(length=127), nullable=True))
        batch_op.add_column(sa.Column('size_bytes', sa.Integer(), nullable=True))

    with op.batch_alter_table('evidence_attachments') as batch_op:
        batch_op.alter_column('filename', existing_type=sa.String(length=255), nullable=False)
        batch_op.alter_column('mime_type', existing_type=sa.String(length=127), nullable=False)
        batch_op.alter_column('size_bytes', existing_type=sa.Integer(), nullable=False)


def downgrade() -> None:
    with op.batch_alter_table('evidence_attachments') as batch_op:
        batch_op.drop_column('size_bytes')
        batch_op.drop_column('mime_type')
        batch_op.drop_column('filename')
