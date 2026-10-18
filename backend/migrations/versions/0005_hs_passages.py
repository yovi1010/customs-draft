"""hs_passages: customs knowledge for HS suggestions (ARCHITECTURE.md §10.1, §17.2).

Legal notes, CN and WCO explanatory notes and BTI rulings, filled by tools/hs_import.py.
Public knowledge shared by every company, so the table has no company_id. ``search`` is a
generated full-text vector ('simple' configuration: the rulings are in many languages).

Revision ID: 0005
Revises: 0004
Create Date: 2026-10-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "hs_passages",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("reference", sa.Text(), nullable=False),
        sa.Column("codes", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("language", sa.String(length=8), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("licence", sa.String(length=16), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=True),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.Column(
            "search",
            postgresql.TSVECTOR(),
            sa.Computed("to_tsvector('simple', title || ' ' || text)", persisted=True),
            nullable=False,
        ),
        sa.UniqueConstraint("source", "reference", name="uq_hs_passages_source"),
    )
    op.create_index("ix_hs_passages_search", "hs_passages", ["search"], postgresql_using="gin")
    op.create_index("ix_hs_passages_codes", "hs_passages", ["codes"], postgresql_using="gin")


def downgrade() -> None:
    op.drop_table("hs_passages")
