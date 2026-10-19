"""hs_passages.embedding: a multilingual vector per passage, for meaning search (§10.1).

Filled by tools/hs_embed.py with the local model in settings (``hs_embedding_model``,
paraphrase-multilingual-MiniLM-L12-v2: 384 dimensions). Another model with another size
is a new migration. Searched by cosine distance through an HNSW index.

Revision ID: 0006
Revises: 0005
Create Date: 2026-10-19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DIMENSIONS = 384


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.add_column("hs_passages", sa.Column("embedding", Vector(DIMENSIONS), nullable=True))
    op.create_index(
        "ix_hs_passages_embedding",
        "hs_passages",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )


def downgrade() -> None:
    op.drop_index("ix_hs_passages_embedding", table_name="hs_passages")
    op.drop_column("hs_passages", "embedding")
