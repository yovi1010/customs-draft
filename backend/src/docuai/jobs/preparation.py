"""Load what the database holds about how a packet was read, for the Preparation summary.

Documents with their page ranges, how each page was read (text layer or OCR), the
extractor versions of the stored observations, and the models the trace recorded
(ARCHITECTURE.md §5.6). The summary itself is computed in draft/preparation.py.
"""

from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from docuai.db.tables import Document, File, LlmCall, ObservationRow, Page
from docuai.draft.model import DraftState
from docuai.draft.preparation import (
    DocumentReading,
    ModelUse,
    Preparation,
    TextSource,
    preparation,
)


async def load_preparation(
    db: AsyncSession, *, company_id: str, packet_id: str, state: DraftState, taric_date: date
) -> Preparation:
    documents = await db.scalars(
        select(Document).where(Document.company_id == company_id, Document.packet_id == packet_id)
    )
    pages = await db.execute(
        select(Page.file_id, Page.number, Page.text_source)
        .join(File, File.id == Page.file_id)
        .where(Page.company_id == company_id, File.packet_id == packet_id)
    )
    read: dict[tuple[str, int], TextSource] = {
        (file_id, number): "ocr" if source == "ocr" else "native"
        for file_id, number, source in pages
    }
    readings = [
        DocumentReading(
            document_id=d.document_key,
            first_page=d.first_page,
            last_page=d.last_page,
            text_sources=tuple(
                read[(d.file_id, n)]
                for n in range(d.first_page, d.last_page + 1)
                if (d.file_id, n) in read
            ),
        )
        for d in documents
    ]
    versions = await db.scalars(
        select(ObservationRow.extractor_version)
        .where(ObservationRow.company_id == company_id, ObservationRow.packet_id == packet_id)
        .distinct()
    )
    calls = await db.execute(
        select(LlmCall.stage, LlmCall.provider, LlmCall.model)
        .where(LlmCall.company_id == company_id, LlmCall.packet_id == packet_id)
        .distinct()
    )
    return preparation(
        state,
        readings,
        taric_date=taric_date,
        extractor_versions=versions,
        models=(
            ModelUse(stage=stage or "", provider=provider, model=model)
            for stage, provider, model in calls
        ),
    )
