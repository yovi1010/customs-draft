"""Database schema v1 (ARCHITECTURE.md §8, §17). Every row carries ``company_id``, except
hs_passages: public customs knowledge shared by every company (no tenant data in it).

Tables mirror the domain: companies and users (accounts), packets and their files,
pages and documents (ingest), observations (immutable facts), commands (append-only
user decisions), company_memory (append-only terms users mapped), stage_results (the
stage cache), jobs (the queue) and llm_calls (record/replay and trace). The draft itself
is never stored: it is a projection.

Observations, commands and company memory are immutable at the database level too: a trigger in
the migration rejects UPDATE on them.
"""

from datetime import date, datetime
from decimal import Decimal

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    MetaData,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


EMBEDDING_DIMENSIONS = 384  # hs_embedding_model's size (migration 0006)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


def _now() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


def _company() -> Mapped[str]:
    return mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)


def _packet() -> Mapped[str]:
    return mapped_column(ForeignKey("packets.id", ondelete="CASCADE"), index=True)


class Company(Base):
    __tablename__ = "companies"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    # The company's own row: company_id equals id, so the rule "company_id on every row" holds.
    company_id: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(Text)
    export_settings: Mapped[dict[str, object]] = mapped_column(JSONB, server_default="{}")
    created_at: Mapped[datetime] = _now()
    __table_args__ = (CheckConstraint("company_id = id", name="self"),)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    company_id: Mapped[str] = _company()
    username: Mapped[str] = mapped_column(String(80), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(16))
    locale: Mapped[str] = mapped_column(String(8), server_default="bg")
    is_active: Mapped[bool] = mapped_column(server_default="true")
    created_at: Mapped[datetime] = _now()
    __table_args__ = (CheckConstraint("role in ('admin', 'member')", name="role"),)


class Session(Base):
    """Server-side session. Only the SHA-256 of the cookie token is stored."""

    __tablename__ = "sessions"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # sha256(token) hex
    company_id: Mapped[str] = _company()
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = _now()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class Packet(Base):
    __tablename__ = "packets"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    company_id: Mapped[str] = _company()
    name: Mapped[str] = mapped_column(Text)
    # "processing", "ready", "needs_attention", or "failed" (the job gave up: see ``error``).
    status: Mapped[str] = mapped_column(String(24), server_default="processing")
    error: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = _now()
    delete_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class File(Base):
    __tablename__ = "files"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    company_id: Mapped[str] = _company()
    packet_id: Mapped[str] = _packet()
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    filename: Mapped[str] = mapped_column(Text)
    media_type: Mapped[str] = mapped_column(String(100))
    size: Mapped[int] = mapped_column(BigInteger)
    storage_key: Mapped[str] = mapped_column(Text)
    # "ok" (stored), "read", "unreadable" (not a readable file) or "failed" (OCR or
    # segmentation failed: see ``error``).
    status: Mapped[str] = mapped_column(String(20), server_default="ok")
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _now()


class Page(Base):
    __tablename__ = "pages"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    company_id: Mapped[str] = _company()
    file_id: Mapped[str] = mapped_column(ForeignKey("files.id", ondelete="CASCADE"), index=True)
    page_key: Mapped[str] = mapped_column(String(80))  # f"{sha256}:{n}" (§6.1)
    number: Mapped[int] = mapped_column(Integer)
    width: Mapped[Decimal] = mapped_column(Numeric)
    height: Mapped[Decimal] = mapped_column(Numeric)
    rotation: Mapped[int] = mapped_column(Integer, server_default="0")
    text_source: Mapped[str] = mapped_column(String(8))
    render_key: Mapped[str | None] = mapped_column(Text)
    lines: Mapped[list[dict[str, object]] | None] = mapped_column(JSONB)  # layout lines (§10.2)
    __table_args__ = (
        UniqueConstraint("company_id", "file_id", "number"),
        CheckConstraint("text_source in ('native', 'ocr')", name="text_source"),
    )


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    company_id: Mapped[str] = _company()
    packet_id: Mapped[str] = _packet()
    file_id: Mapped[str] = mapped_column(ForeignKey("files.id", ondelete="CASCADE"))
    document_key: Mapped[str] = mapped_column(String(100))  # f"{sha256}:{first}-{last}" (§6.1)
    first_page: Mapped[int] = mapped_column(Integer)
    last_page: Mapped[int] = mapped_column(Integer)
    doc_type: Mapped[str] = mapped_column(String(40))
    type_confidence: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
    language: Mapped[str | None] = mapped_column(String(8))
    decimal_separator: Mapped[str | None] = mapped_column(String(1))
    status: Mapped[str] = mapped_column(String(16), server_default="processing")
    error: Mapped[str | None] = mapped_column(Text)  # why extraction failed (status "failed")
    __table_args__ = (UniqueConstraint("company_id", "packet_id", "document_key"),)


class ObservationRow(Base):
    """An immutable fact; ``payload`` is the full facts.Observation model as JSON.

    The id is content-addressed, so the same document dropped in two packets gives the same
    ids: the key includes the packet, and each packet keeps its own facts (migration 0008).
    """

    __tablename__ = "observations"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # observation_id
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"), primary_key=True)
    packet_id: Mapped[str] = mapped_column(
        ForeignKey("packets.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    document_id: Mapped[str] = mapped_column(String(100), index=True)
    field_key: Mapped[str] = mapped_column(String(80))
    row_id: Mapped[str | None] = mapped_column(String(60))
    extractor_version: Mapped[str] = mapped_column(String(80))
    payload: Mapped[dict[str, object]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = _now()


class CommandRow(Base):
    """An append-only user decision; ``seq`` is the append order used by project()."""

    __tablename__ = "commands"
    seq: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    id: Mapped[str] = mapped_column(String(40), unique=True)  # command_id
    company_id: Mapped[str] = _company()
    packet_id: Mapped[str] = _packet()
    actor: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(32))
    target: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict[str, object]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = _now()
    __table_args__ = (
        CheckConstraint("actor like 'usr-%' or actor like 'system:%'", name="actor"),
        Index("ix_commands_packet_seq", "packet_id", "seq"),
    )


class CompanyMemoryRow(Base):
    """A term a company's user mapped (draft/memory.py). Append-only; it outlives the packet
    it was learned on, so the command is referenced by id, not by foreign key."""

    __tablename__ = "company_memory"
    seq: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    company_id: Mapped[str] = _company()
    kind: Mapped[str] = mapped_column(String(32))  # "package_kind"
    printed: Mapped[str] = mapped_column(Text)  # folded term
    value: Mapped[str] = mapped_column(String(40))
    command_id: Mapped[str] = mapped_column(String(40))
    actor: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = _now()
    __table_args__ = (
        CheckConstraint("actor like 'usr-%'", name="actor"),
        Index("ix_company_memory_company_kind", "company_id", "kind", "seq"),
    )


class StageResult(Base):
    __tablename__ = "stage_results"
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    company_id: Mapped[str] = _company()
    stage: Mapped[str] = mapped_column(String(32))
    input_hash: Mapped[str] = mapped_column(String(64))
    version: Mapped[str] = mapped_column(String(80))
    output: Mapped[dict[str, object]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = _now()
    __table_args__ = (UniqueConstraint("company_id", "stage", "input_hash", "version"),)


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    company_id: Mapped[str] = _company()
    packet_id: Mapped[str | None] = mapped_column(ForeignKey("packets.id", ondelete="CASCADE"))
    stage: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16), server_default="queued")
    payload: Mapped[dict[str, object]] = mapped_column(JSONB)
    attempts: Mapped[int] = mapped_column(Integer, server_default="0")
    run_after: Mapped[datetime] = _now()
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _now()
    __table_args__ = (
        CheckConstraint("status in ('queued', 'running', 'done', 'failed')", name="status"),
        Index("ix_jobs_claim", "status", "run_after"),
    )


class LlmCall(Base):
    __tablename__ = "llm_calls"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # call_id
    company_id: Mapped[str] = _company()
    provider: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(80))
    prompt_hash: Mapped[str] = mapped_column(String(64))
    schema_hash: Mapped[str] = mapped_column(String(64))
    input_hash: Mapped[str] = mapped_column(String(64))
    request: Mapped[dict[str, object]] = mapped_column(JSONB)
    response: Mapped[dict[str, object]] = mapped_column(JSONB)
    latency_ms: Mapped[int] = mapped_column(Integer)
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    packet_id: Mapped[str | None] = mapped_column(ForeignKey("packets.id", ondelete="CASCADE"))
    document_key: Mapped[str | None] = mapped_column(Text)
    stage: Mapped[str | None] = mapped_column(String(32))
    created_at: Mapped[datetime] = _now()
    __table_args__ = (
        Index(
            "ix_llm_calls_replay_key",
            "company_id", "provider", "model", "prompt_hash", "schema_hash", "input_hash",
        ),
        Index("ix_llm_calls_packet", "company_id", "packet_id"),
    )  # fmt: skip


class HsPassage(Base):
    """Customs knowledge for HS suggestions (hs/knowledge.py); public, so not per company."""

    __tablename__ = "hs_passages"
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    source: Mapped[str] = mapped_column(String(16))
    reference: Mapped[str] = mapped_column(Text)
    codes: Mapped[list[str]] = mapped_column(ARRAY(Text))
    language: Mapped[str] = mapped_column(String(8))
    title: Mapped[str] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)
    licence: Mapped[str] = mapped_column(String(16))
    valid_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    valid_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    search: Mapped[str] = mapped_column(
        TSVECTOR, Computed("to_tsvector('simple', title || ' ' || text)", persisted=True)
    )
    # Meaning search (migration 0006): filled by tools/hs_embed.py, null until then.
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIMENSIONS))
    __table_args__ = (
        UniqueConstraint("source", "reference"),
        Index("ix_hs_passages_search", "search", postgresql_using="gin"),
        Index("ix_hs_passages_codes", "codes", postgresql_using="gin"),
        Index(
            "ix_hs_passages_embedding", "embedding", postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )  # fmt: skip
