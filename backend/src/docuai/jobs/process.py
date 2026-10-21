"""The process_packet job: run the pipeline over a packet's stored files and save the facts.

Only facts are saved (documents, observations); the draft is projected on read. The
packet status follows the result: ready, or needs_attention when blockers or decisions are
open. Each file is marked read, unreadable or failed as soon as it is, so the workspace shows
progress. A job that fails for good marks the packet failed (``mark_failed``), so the user
sees it instead of "processing" forever.
"""

import asyncio

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from docuai.db.events import notify
from docuai.db.tables import File, Packet
from docuai.draft.findings import Severity
from docuai.jobs.pipeline import PipelineDeps, run_packet
from docuai.jobs.store import StoredDocument, save_documents, save_observations
from docuai.jobs.trace import save_trace

NEEDS_ATTENTION = frozenset({Severity.BLOCKER, Severity.DECISION})


async def process_packet(
    db: AsyncSession, deps: PipelineDeps, *, company_id: str, packet_id: str
) -> str:
    """Returns the new packet status."""
    files = await db.scalars(
        select(File)
        .where(File.company_id == company_id, File.packet_id == packet_id)
        .order_by(File.created_at, File.filename)
    )
    rows = list(files)
    contents = [(row.filename, await deps.storage.get(row.storage_key)) for row in rows]
    file_ids = {row.filename: row.id for row in rows}
    packet = await db.scalar(
        select(Packet).where(Packet.company_id == company_id, Packet.id == packet_id)
    )
    on = packet.created_at.date() if packet is not None else None  # the date the view uses
    lock = asyncio.Lock()  # files finish concurrently; the session takes one write at a time

    async def file_read(name: str, status: str, error: str | None) -> None:
        async with lock:
            await db.execute(
                update(File)
                .where(File.company_id == company_id, File.id == file_ids[name])
                .values(status=status, error=error)
            )
            await notify(db, company_id=company_id, packet_id=packet_id, event="draft.updated")
            await db.commit()

    run = await run_packet(contents, deps, reference_date=on, on_file_read=file_read)
    await save_documents(
        db,
        company_id=company_id,
        packet_id=packet_id,
        documents=[
            StoredDocument(
                info=document.info,
                file_id=file_ids[document.filename],
                first_page=document.pages[0],
                last_page=document.pages[1],
                status="failed" if document.info.error else "ready",
                error=document.info.error,
            )
            for document in run.documents
        ],
    )
    if run.unreadable_files:
        await db.execute(
            update(File)
            .where(
                File.company_id == company_id,
                File.packet_id == packet_id,
                File.filename.in_(run.unreadable_files),
            )
            .values(status="unreadable")
        )
    for failure in run.failed_files:
        await db.execute(
            update(File)
            .where(
                File.company_id == company_id,
                File.packet_id == packet_id,
                File.filename == failure.name,
            )
            .values(status="failed", error=failure.reason)
        )
    await save_trace(db, company_id=company_id, packet_id=packet_id, run=run, file_ids=file_ids)
    await save_observations(
        db, company_id=company_id, packet_id=packet_id, observations=run.observations
    )
    # Blockers and decisions need the user; checks and info are in the queue, not the status.
    open_findings = [
        f for f in run.state.findings if not f.accepted and f.severity in NEEDS_ATTENTION
    ]
    status = "needs_attention" if open_findings or run.problems else "ready"
    await db.execute(
        update(Packet)
        .where(Packet.company_id == company_id, Packet.id == packet_id)
        .values(status=status)
    )
    await notify(db, company_id=company_id, packet_id=packet_id, event="draft.updated")
    await db.commit()
    return status


async def mark_failed(db: AsyncSession, *, company_id: str, packet_id: str, error: str) -> None:
    """The job gave up: the packet is failed, with the reason, and the workspace is told."""
    await db.execute(
        update(Packet)
        .where(Packet.company_id == company_id, Packet.id == packet_id)
        .values(status="failed", error=error[:2000])
    )
    await notify(db, company_id=company_id, packet_id=packet_id, event="draft.updated")
    await db.commit()
