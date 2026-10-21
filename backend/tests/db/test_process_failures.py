"""What the store keeps about failures, and the failed packet status (`poe test-db`)."""

from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from docuai.accounts.service import create_company_with_admin
from docuai.db.tables import Document, File, Packet
from docuai.draft.documents import DocumentInfo
from docuai.facts.layout import SourceFile
from docuai.jobs.process import mark_failed
from docuai.jobs.store import (
    StoredDocument,
    add_file,
    create_packet,
    list_packets,
    load_projection_data,
    save_documents,
)


async def test_failed_files_and_documents_reach_the_projection(
    db: AsyncSession, tmp_path: Path
) -> None:
    admin = await create_company_with_admin(db, company_name="A", username="b", password="x" * 12)
    packet_id = await create_packet(
        db, company_id=admin.company_id, user_id=admin.user_id, name="TR-0412"
    )
    for name, sha in (("cmr.pdf", "a"), ("invoice.pdf", "b")):
        await add_file(
            db,
            company_id=admin.company_id,
            packet_id=packet_id,
            file=SourceFile(
                file_id=f"file-{sha}",
                sha256=sha * 64,
                filename=name,
                media_type="application/pdf",
                size=1,
                storage_key=f"sha256/{sha}{sha}/{sha * 64}",
            ),
        )
    rows = {
        f.filename: f for f in await db.scalars(select(File).where(File.packet_id == packet_id))
    }
    rows["cmr.pdf"].status, rows["cmr.pdf"].error = "failed", "provider returned 503"
    await save_documents(
        db,
        company_id=admin.company_id,
        packet_id=packet_id,
        documents=[
            StoredDocument(
                info=DocumentInfo(
                    document_id="inv", doc_type="commercial_invoice", error="KeyError: 'p9L1'"
                ),
                file_id=rows["invoice.pdf"].id,
                first_page=1,
                last_page=1,
                status="failed",
                error="KeyError: 'p9L1'",
            )
        ],
    )
    await db.commit()

    data = await load_projection_data(db, admin.company_id, packet_id)
    assert [(f.name, f.reason) for f in data.failed_files] == [("cmr.pdf", "provider returned 503")]
    assert data.documents[0].error == "KeyError: 'p9L1'"
    stored = await db.scalar(select(Document).where(Document.packet_id == packet_id))
    assert stored is not None
    assert (stored.status, stored.error) == ("failed", "KeyError: 'p9L1'")


async def test_mark_failed_sets_the_packet_status_and_reason(db: AsyncSession) -> None:
    admin = await create_company_with_admin(db, company_name="A", username="b", password="x" * 12)
    packet_id = await create_packet(
        db, company_id=admin.company_id, user_id=admin.user_id, name="TR-0412"
    )
    await db.commit()
    await mark_failed(
        db, company_id=admin.company_id, packet_id=packet_id, error="RuntimeError: boom"
    )
    assert [p.status for p in await list_packets(db, admin.company_id)] == ["failed"]
    packet = await db.scalar(select(Packet).where(Packet.id == packet_id))
    assert packet is not None
    assert packet.error == "RuntimeError: boom"
