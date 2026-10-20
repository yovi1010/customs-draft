"""company_memory: terms a company's users mapped, e.g. a supplier's package code (M4).

Revision ID: 0007
Revises: 0006
Create Date: 2026-10-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "company_memory",
        sa.Column("seq", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column(
            "company_id",
            sa.String(40),
            sa.ForeignKey("companies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("printed", sa.Text(), nullable=False),
        sa.Column("value", sa.String(40), nullable=False),
        sa.Column("command_id", sa.String(40), nullable=False),
        sa.Column("actor", sa.String(80), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("actor like 'usr-%'", name="ck_company_memory_actor"),
    )
    op.create_index("ix_company_memory_company_id", "company_memory", ["company_id"])
    op.create_index(
        "ix_company_memory_company_kind", "company_memory", ["company_id", "kind", "seq"]
    )
    # Append-only, like commands (DocuAI rule 2): the function exists since 0001.
    op.execute(
        "CREATE TRIGGER company_memory_immutable BEFORE UPDATE ON company_memory "
        "FOR EACH ROW EXECUTE FUNCTION docuai_reject_update()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS company_memory_immutable ON company_memory")
    op.drop_table("company_memory")
