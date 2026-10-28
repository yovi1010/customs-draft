"""The extract_document job: re-read one document after the user changed its type (§5.2, §5.5).

``SetDocumentType`` only records the user's decision. When the new type has an extractor,
the command also queues this job and marks the document "processing", so the workspace
shows it as being read. The job reads the stored file's pages again (ingest is cheap, the
OCR call replays from the stage cache, segmentation is not repeated), extracts the
document's page range with the new type's extractor and saves the new observations next to
the old ones: facts are never edited (§3 rule 1). The projection then uses the observations
of the extractor the document's current type reads with (``draft.documents``).
"""

from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from docuai.db.events import notify
from docuai.db.tables import Document, File
from docuai.draft.commands import Command, SetDocumentType
from docuai.draft.document_types import load_document_types
from docuai.draft.paths import DocumentPath
from docuai.extract.evidence import DocumentPages
from docuai.jobs.pipeline import PipelineDeps, read_document, read_pages
from docuai.jobs.queue import enqueue
from docuai.jobs.store import save_observations

READING = "processing"  # Document.status while a job reads it


async def queue_reextract(db: AsyncSession, *, company_id: str, command: Command) -> bool:
    """Queue the re-read a type change needs; False when the new type is not extracted."""
    if not isinstance(command, SetDocumentType) or not isinstance(command.path, DocumentPath):
        return False
    if load_document_types().extractor(command.doc_type) is None:
        return False
    document_id = command.path.document_id
    changed = await db.execute(
        update(Document)
        .where(
            Document.company_id == company_id,
            Document.packet_id == command.packet_id,
            Document.document_key == document_id,
        )
        .values(status=READING)
    )
    if changed.rowcount == 0:  # type: ignore[attr-defined]  # an orphaned target: nothing to read
        return False
    await enqueue(
        db,
        company_id=company_id,
        stage="extract_document",
        packet_id=command.packet_id,
        payload={"document_id": document_id, "doc_type": command.doc_type},
    )
    return True


async def reading_documents(
    db: AsyncSession, *, company_id: str, packet_id: str
) -> tuple[str, ...]:
    """The documents a job is reading now, for the workspace's "reading" state."""
    rows = await db.scalars(
        select(Document.document_key)
        .where(
            Document.company_id == company_id,
            Document.packet_id == packet_id,
            Document.status == READING,
        )
        .order_by(Document.document_key)
    )
    return tuple(rows)


async def reextract_document(
    db: AsyncSession,
    deps: PipelineDeps,
    *,
    company_id: str,
    packet_id: str,
    document_id: str,
    doc_type: str,
) -> None:
    document = await db.scalar(
        select(Document).where(
            Document.company_id == company_id,
            Document.packet_id == packet_id,
            Document.document_key == document_id,
        )
    )
    file = (
        await db.scalar(
            select(File).where(File.company_id == company_id, File.id == document.file_id)
        )
        if document is not None
        else None
    )
    if document is None or file is None:
        return  # the packet was deleted meanwhile
    ingested, _ = await read_pages(file.filename, await deps.storage.get(file.storage_key), deps)
    pages = DocumentPages(
        document_id=document_id,
        doc_type=doc_type,
        file_id=ingested.file.file_id,
        file_sha256=ingested.file.sha256,
        pages=tuple(
            p for p in ingested.pages if document.first_page <= p.number <= document.last_page
        ),
    )
    read = await read_document(pages, file.filename, deps, document.type_confidence or Decimal(0))
    await save_observations(
        db, company_id=company_id, packet_id=packet_id, observations=read.observations
    )
    info = read.document.info
    # The detected type stays as segmentation gave it; the command carries the user's type.
    document.status = "failed" if info.error else "ready"
    document.error = info.error
    if info.decimal_separator is not None:
        document.decimal_separator = info.decimal_separator
    await notify(db, company_id=company_id, packet_id=packet_id, event="draft.updated")
    await db.commit()


async def mark_document_failed(
    db: AsyncSession, *, company_id: str, packet_id: str, document_id: str, error: str
) -> None:
    """The job gave up: the document is failed (DOC-05), the packet's other values stay."""
    await db.execute(
        update(Document)
        .where(
            Document.company_id == company_id,
            Document.packet_id == packet_id,
            Document.document_key == document_id,
        )
        .values(status="failed", error=error[:2000])
    )
    await notify(db, company_id=company_id, packet_id=packet_id, event="draft.updated")
    await db.commit()
