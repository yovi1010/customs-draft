"""Packet services behind the API (thin routes call exactly one of these).

The draft is projected on every read and after every command; it is never stored.
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from functools import lru_cache

from pydantic import BaseModel, ConfigDict, JsonValue, TypeAdapter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from docuai.checks.catalogue import Tolerances, load_tolerances
from docuai.core.ids import new_id
from docuai.core.recording import RecordingMode
from docuai.core.settings import get_settings
from docuai.db.engine import get_sessionmaker
from docuai.db.events import notify
from docuai.db.stage_cache import DbRecorder
from docuai.db.tables import File, Packet
from docuai.draft.commands import Command
from docuai.draft.model import DraftState
from docuai.draft.precedence import PrecedenceTable, load_precedence
from docuai.draft.preparation import Preparation
from docuai.draft.template import DeclarationTemplate, load_template
from docuai.facts.layout import SourceFile
from docuai.ingest.pdf import sniff_media_type
from docuai.ingest.storage import Storage, content_key
from docuai.jobs.enrich import HsServices, ReferenceServices, enriched_state
from docuai.jobs.memory import load_memory, remember
from docuai.jobs.preparation import load_preparation
from docuai.jobs.providers import knowledge, llm_role
from docuai.jobs.queue import enqueue
from docuai.jobs.reextract import queue_reextract, reading_documents
from docuai.jobs.store import (
    PacketSummary,
    add_file,
    append_command,
    create_packet,
    load_projection_data,
)
from docuai.projection.project import ProjectionInputs
from docuai.reference.conditions import ConditionsClient
from docuai.reference.rates import RatesClient
from docuai.reference.supplementary import SupplementaryClient
from docuai.reference.taric import TaricClient

COMMANDS: TypeAdapter[Command] = TypeAdapter(Command)


class PacketNotFoundError(LookupError):
    pass


class FileSummary(BaseModel):
    """A file dropped into the packet, and how far reading it got (the workspace progress)."""

    model_config = ConfigDict(frozen=True)

    sha256: str
    filename: str
    status: str  # "ok" (stored, not read yet), "read", "unreadable" or "failed"


class PacketView(BaseModel):
    model_config = ConfigDict(frozen=True)

    packet: PacketSummary
    state: DraftState
    preparation: Preparation
    files: tuple[FileSummary, ...] = ()
    reading_documents: tuple[str, ...] = ()  # re-read after a type change (§5.2): "reading"


class CommandRequest(BaseModel):
    """A command as the browser sends it; the server adds id, actor, packet and time."""

    model_config = ConfigDict(extra="forbid")

    kind: str
    target: str
    before: str | None = None
    value: str | None = None
    observation_id: str | None = None
    doc_type: str | None = None
    new_document_id: str | None = None
    suggestion_id: str | None = None
    finding_id: str | None = None
    note: str | None = None
    enabled: bool | None = None
    reverted_command_id: str | None = None


@lru_cache(maxsize=1)
def _rules() -> tuple[PrecedenceTable, Tolerances, DeclarationTemplate]:
    return load_precedence(), load_tolerances(), load_template()


async def create_from_upload(
    db: AsyncSession,
    storage: Storage,
    *,
    company_id: str,
    user_id: str,
    files: Sequence[tuple[str, bytes]],
) -> str:
    """Store the files, create the packet and queue its processing. Returns the packet id."""
    name = files[0][0].rsplit(".", 1)[0] if files else "packet"
    packet_id = await create_packet(db, company_id=company_id, user_id=user_id, name=name)
    for filename, data in files:
        sha256, _ = content_key(data)
        key = await storage.put(data)
        await add_file(
            db,
            company_id=company_id,
            packet_id=packet_id,
            file=SourceFile(
                file_id=f"file-{sha256[:24]}",
                sha256=sha256,
                filename=filename,
                media_type=sniff_media_type(data) or "application/pdf",
                size=len(data),
                storage_key=key,
            ),
        )
    await enqueue(db, company_id=company_id, stage="process_packet", packet_id=packet_id)
    await db.commit()
    return packet_id


async def view_packet(db: AsyncSession, *, company_id: str, packet_id: str) -> PacketView:
    packet = await db.scalar(
        select(Packet).where(Packet.company_id == company_id, Packet.id == packet_id)
    )
    if packet is None:
        raise PacketNotFoundError(packet_id)
    data = await load_projection_data(db, company_id, packet_id)
    precedence, tolerances, template = _rules()
    inputs = ProjectionInputs(
        documents=data.documents,
        observations=data.observations,
        commands=data.commands,
        precedence=precedence,
        tolerances=tolerances,
        template=template,
        unreadable_files=data.unreadable_files,
        failed_files=data.failed_files,
        memory=await load_memory(db, company_id),
    )
    recorder = DbRecorder(get_sessionmaker(), company_id)
    settings = get_settings()
    mode = settings.recording_mode
    # HS suggestions only replay here: the worker makes the calls, a view never waits on them.
    hs = llm_role(settings, settings.hs_model, recorder, RecordingMode.REPLAY)
    on = packet.created_at.date()
    state, _ = await enriched_state(
        inputs,
        ReferenceServices(
            taric=TaricClient(recorder=recorder, mode=mode),
            rates=RatesClient(recorder=recorder, mode=mode),
            supplementary=SupplementaryClient(recorder=recorder, mode=mode),
            conditions=ConditionsClient(recorder=recorder, mode=mode),
        ),
        HsServices(
            client=hs.client,
            model=hs.model,
            knowledge=knowledge(settings, recorder, RecordingMode.REPLAY),
        ),
        on,
    )
    files = await db.scalars(
        select(File)
        .where(File.company_id == company_id, File.packet_id == packet_id)
        .order_by(File.created_at, File.filename)
    )
    return PacketView(
        reading_documents=await reading_documents(db, company_id=company_id, packet_id=packet_id),
        files=tuple(
            FileSummary(sha256=f.sha256, filename=f.filename, status=f.status) for f in files
        ),
        packet=PacketSummary(
            packet_id=packet.id,
            name=packet.name,
            status=packet.status,
            created_at=packet.created_at,
        ),
        state=state,
        preparation=await load_preparation(
            db, company_id=company_id, packet_id=packet_id, state=state, taric_date=on
        ),
    )


async def apply_command(
    db: AsyncSession, *, company_id: str, user_id: str, packet_id: str, request: CommandRequest
) -> PacketView:
    """Validate and append one user command, then return the newly projected packet."""
    seen = await view_packet(db, company_id=company_id, packet_id=packet_id)  # 404 before writing
    fields: dict[str, JsonValue] = {
        key: value for key, value in request.model_dump().items() if value is not None
    }
    command = COMMANDS.validate_python(
        fields
        | {
            "command_id": new_id("cmd"),
            "packet_id": packet_id,
            "actor": user_id,
            "created_at": datetime.now(UTC),
        }
    )
    _ = command.path  # raises ValueError for an unknown or malformed target
    await append_command(db, company_id=company_id, command=command)
    await queue_reextract(db, company_id=company_id, command=command)  # a type change re-reads
    data = await load_projection_data(db, company_id, packet_id)
    await remember(
        db,
        company_id=company_id,
        command=command,
        observations=data.observations,
        active=seen.state.documents,
    )
    await notify(db, company_id=company_id, packet_id=packet_id, event="draft.updated")
    await db.commit()
    return await view_packet(db, company_id=company_id, packet_id=packet_id)


class StoredFile(BaseModel):
    model_config = ConfigDict(frozen=True)

    data: bytes
    media_type: str
    filename: str


async def read_file(
    db: AsyncSession, storage: Storage, *, company_id: str, packet_id: str, sha256: str
) -> StoredFile:
    """A packet's original file, for the inspector's page view. Company- and packet-scoped."""
    row = await db.scalar(
        select(File)
        .where(File.company_id == company_id, File.packet_id == packet_id, File.sha256 == sha256)
        .limit(1)
    )
    if row is None:
        raise PacketNotFoundError(f"{packet_id}/{sha256}")
    return StoredFile(
        data=await storage.get(row.storage_key), media_type=row.media_type, filename=row.filename
    )
