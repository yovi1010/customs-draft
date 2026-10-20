"""observations: the primary key includes the packet.

Observation ids are content-addressed, so the same file dropped in a second packet gives
the same ids; with (id, company_id) as the key, the second packet's facts were skipped
(ON CONFLICT DO NOTHING) and it had none.

Revision ID: 0008
Revises: 0007
Create Date: 2026-10-20
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("pk_observations", "observations", type_="primary")
    op.create_primary_key("pk_observations", "observations", ["id", "company_id", "packet_id"])


def downgrade() -> None:
    # Keeps one row per (id, company_id): facts repeated in later packets are dropped.
    op.execute(
        "DELETE FROM observations a USING observations b "
        "WHERE a.id = b.id AND a.company_id = b.company_id AND a.ctid > b.ctid"
    )
    op.drop_constraint("pk_observations", "observations", type_="primary")
    op.create_primary_key("pk_observations", "observations", ["id", "company_id"])
