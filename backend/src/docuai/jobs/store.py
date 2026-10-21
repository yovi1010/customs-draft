"""Packet persistence: packets, files, documents, observations, commands (ARCHITECTURE.md §8).

Rows hold the Pydantic models as JSON; everything leaving this module is validated back
into those models. Every query is scoped by company_id. Observations are inserted once
(content-addressed, ON CONFLICT DO NOTHING); commands only ever get appended.
"""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel, ConfigDict, TypeAdapter
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from docuai.core.ids import new_id
from docuai.core.numbers import DecimalSeparator
from docuai.db.tables import CommandRow, Document, File, ObservationRow, Packet
from docuai.draft.commands import Command
from docuai.draft.documents import DocumentInfo
from docuai.draft.model import FileFailure
from docuai.facts.layout import SourceFile
from docuai.facts.observations import Observation

RETENTION = timedelta(days=4)  # ARCHITECTURE.md §17
COMMANDS: TypeAdapter[Command] = TypeAdapter(Command)


class PacketSummary(BaseModel):
    model_config = ConfigDict(frozen=True)

    packet_id: str
    name: str
    status: str
    created_at: datetime


class StoredDocument(BaseModel):
    model_config = ConfigDict(frozen=True)

    info: DocumentInfo
    file_id: str
    first_page: int
    last_page: int
    status: str  # "ready", or "failed" with ``error``
    error: str | None = None


async def create_packet(db: AsyncSession, *, company_id: str, user_id: str, name: str) -> str:
    packet_id = new_id("pkt")
    db.add(
        Packet(
            id=packet_id,
            company_id=company_id,
            name=name,
            created_by=user_id,
            delete_after=datetime.now(UTC) + RETENTION,
        )
    )
    await db.flush()
    return packet_id


async def add_file(db: AsyncSession, *, company_id: str, packet_id: str, file: SourceFile) -> None:
    db.add(
        File(
            id=new_id("fil"),
            company_id=company_id,
            packet_id=packet_id,
            sha256=file.sha256,
            filename=file.filename,
            media_type=file.media_type,
            size=file.size,
            storage_key=file.storage_key,
        )
    )
    await db.flush()


async def list_packets(db: AsyncSession, company_id: str) -> tuple[PacketSummary, ...]:
    rows = await db.scalars(
        select(Packet).where(Packet.company_id == company_id).order_by(Packet.created_at.desc())
    )
    return tuple(
        PacketSummary(packet_id=p.id, name=p.name, status=p.status, created_at=p.created_at)
        for p in rows
    )


async def packet_exists(db: AsyncSession, company_id: str, packet_id: str) -> bool:
    found = await db.scalar(
        select(Packet.id).where(Packet.company_id == company_id, Packet.id == packet_id)
    )
    return found is not None


async def save_documents(
    db: AsyncSession, *, company_id: str, packet_id: str, documents: Sequence[StoredDocument]
) -> None:
    for document in documents:
        statement = insert(Document).values(
            id=new_id("doc"),
            company_id=company_id,
            packet_id=packet_id,
            file_id=document.file_id,
            document_key=document.info.document_id,
            first_page=document.first_page,
            last_page=document.last_page,
            doc_type=document.info.doc_type,
            decimal_separator=document.info.decimal_separator,
            status=document.status,
            error=document.error,
        )
        await db.execute(
            statement.on_conflict_do_update(
                index_elements=["company_id", "packet_id", "document_key"],
                set_={
                    "doc_type": statement.excluded.doc_type,
                    "decimal_separator": statement.excluded.decimal_separator,
                    "status": statement.excluded.status,
                    "error": statement.excluded.error,
                },
            )
        )


async def save_observations(
    db: AsyncSession, *, company_id: str, packet_id: str, observations: Sequence[Observation]
) -> None:
    for observation in observations:
        await db.execute(
            insert(ObservationRow)
            .values(
                id=observation.observation_id,
                company_id=company_id,
                packet_id=packet_id,
                document_id=observation.source.document_id,
                field_key=observation.field_key,
                row_id=observation.row_id,
                extractor_version=observation.extractor_version,
                payload=observation.model_dump(mode="json"),
            )
            .on_conflict_do_nothing()
        )


async def append_command(db: AsyncSession, *, company_id: str, command: Command) -> None:
    db.add(
        CommandRow(
            id=command.command_id,
            company_id=company_id,
            packet_id=command.packet_id,
            actor=command.actor,
            kind=command.kind,
            target=command.target,
            payload=command.model_dump(mode="json"),
        )
    )
    await db.flush()


class ProjectionData(BaseModel):
    model_config = ConfigDict(frozen=True)

    documents: tuple[DocumentInfo, ...]
    observations: tuple[Observation, ...]
    commands: tuple[Command, ...]
    unreadable_files: tuple[str, ...] = ()
    failed_files: tuple[FileFailure, ...] = ()


async def load_projection_data(db: AsyncSession, company_id: str, packet_id: str) -> ProjectionData:
    """Everything project() needs for a packet, commands in append order."""
    documents = await db.scalars(
        select(Document)
        .where(Document.company_id == company_id, Document.packet_id == packet_id)
        .order_by(Document.document_key)
    )
    observations = await db.scalars(
        select(ObservationRow.payload).where(
            ObservationRow.company_id == company_id, ObservationRow.packet_id == packet_id
        )
    )
    commands = await db.scalars(
        select(CommandRow.payload)
        .where(CommandRow.company_id == company_id, CommandRow.packet_id == packet_id)
        .order_by(CommandRow.seq)
    )
    unreadable = await db.scalars(
        select(File.filename)
        .where(
            File.company_id == company_id,
            File.packet_id == packet_id,
            File.status == "unreadable",
        )
        .order_by(File.filename)
    )
    failed = await db.execute(
        select(File.filename, File.error)
        .where(File.company_id == company_id, File.packet_id == packet_id, File.status == "failed")
        .order_by(File.filename)
    )
    return ProjectionData(
        unreadable_files=tuple(unreadable),
        failed_files=tuple(FileFailure(name=name, reason=error or "") for name, error in failed),
        documents=tuple(
            DocumentInfo(
                document_id=d.document_key,
                doc_type=d.doc_type,
                decimal_separator=_separator(d.decimal_separator),
                error=d.error,
            )
            for d in documents
        ),
        observations=tuple(Observation.model_validate(p) for p in observations),
        commands=tuple(COMMANDS.validate_python(p) for p in commands),
    )


def _separator(value: str | None) -> DecimalSeparator | None:
    return "," if value == "," else "." if value == "." else None
