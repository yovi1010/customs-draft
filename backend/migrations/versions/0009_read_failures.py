"""files.error, documents.error, packets.error: why reading failed (DOC-04, DOC-05, "failed").

packets.status gains "failed" (the job gave up after its retries).

files.status gains "failed" (stored and opened, but OCR or segmentation failed);
documents.status gains "failed" (segmented, but its extraction failed).

Revision ID: 0009
Revises: 0008
Create Date: 2026-10-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("files", sa.Column("error", sa.Text(), nullable=True))
    op.add_column("documents", sa.Column("error", sa.Text(), nullable=True))
    op.add_column("packets", sa.Column("error", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("packets", "error")
    op.drop_column("documents", "error")
    op.drop_column("files", "error")
