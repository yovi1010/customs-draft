"""Trace store (ARCHITECTURE.md §10.2): page layout lines and calls linked to their packet.

pages.lines holds each page's layout lines (text, polygon, OCR confidence). llm_calls gains
the packet, document and stage a call belongs to, so the debug view can show the chain.

Revision ID: 0003
Revises: 0002
Create Date: 2026-10-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("pages", sa.Column("lines", postgresql.JSONB(), nullable=True))
    op.add_column(
        "llm_calls",
        sa.Column(
            "packet_id",
            sa.String(length=40),
            sa.ForeignKey("packets.id", ondelete="CASCADE"),
            nullable=True,
        ),
    )
    op.add_column("llm_calls", sa.Column("document_key", sa.Text(), nullable=True))
    op.add_column("llm_calls", sa.Column("stage", sa.String(length=32), nullable=True))
    op.create_index("ix_llm_calls_packet", "llm_calls", ["company_id", "packet_id"])


def downgrade() -> None:
    op.drop_index("ix_llm_calls_packet", table_name="llm_calls")
    op.drop_column("llm_calls", "stage")
    op.drop_column("llm_calls", "document_key")
    op.drop_column("llm_calls", "packet_id")
    op.drop_column("pages", "lines")
