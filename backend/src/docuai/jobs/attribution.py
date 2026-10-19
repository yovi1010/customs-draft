"""Error attribution reports for admins (ARCHITECTURE.md §10.2).

Computed on read from what is stored (observations, layout lines, commands); nothing is
written. A packet's report lists each corrected field with its category; the company
report counts categories per extractor version over the packets still kept.
"""

from collections import Counter
from collections.abc import Iterable
from decimal import Decimal

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from docuai.db.tables import File
from docuai.db.tables import Page as PageRow
from docuai.draft.attribution import Attribution, AttributionInputs, ErrorCategory, attribute
from docuai.facts.layout import LayoutLine, Page
from docuai.jobs.packets import view_packet
from docuai.jobs.store import PacketSummary, list_packets, load_projection_data


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True)


class AttributionCount(_Model):
    extractor_version: str | None
    category: ErrorCategory
    count: int


class PacketAttribution(_Model):
    packet_id: str
    attributions: tuple[Attribution, ...]
    counts: tuple[AttributionCount, ...]


class CorrectedPacket(_Model):
    packet: PacketSummary
    corrections: int


class AttributionReport(_Model):
    packets: int  # packets looked at (those still kept, ARCHITECTURE.md §17)
    corrected: tuple[CorrectedPacket, ...]  # those with at least one corrected value
    corrections: int
    counts: tuple[AttributionCount, ...]


async def packet_attribution(
    db: AsyncSession, *, company_id: str, packet_id: str
) -> PacketAttribution:
    view = await view_packet(db, company_id=company_id, packet_id=packet_id)
    data = await load_projection_data(db, company_id, packet_id)
    found = attribute(
        AttributionInputs(
            state=view.state,
            observations=data.observations,
            documents=data.documents,
            pages=await load_pages(db, company_id, packet_id),
        )
    )
    return PacketAttribution(packet_id=packet_id, attributions=found, counts=_counts(found))


async def company_attribution(db: AsyncSession, *, company_id: str) -> AttributionReport:
    packets = await list_packets(db, company_id)
    found: list[Attribution] = []
    corrected: list[CorrectedPacket] = []
    for packet in packets:
        report = await packet_attribution(db, company_id=company_id, packet_id=packet.packet_id)
        found += report.attributions
        if report.attributions:
            corrected.append(CorrectedPacket(packet=packet, corrections=len(report.attributions)))
    return AttributionReport(
        packets=len(packets), corrected=tuple(corrected), corrections=len(found),
        counts=_counts(found),
    )  # fmt: skip


async def load_pages(db: AsyncSession, company_id: str, packet_id: str) -> tuple[Page, ...]:
    """The packet's pages with their layout lines, as the trace store saved them."""
    rows = await db.execute(
        select(PageRow, File.sha256)
        .join(File, File.id == PageRow.file_id)
        .where(PageRow.company_id == company_id, File.packet_id == packet_id)
        .order_by(PageRow.file_id, PageRow.number)
    )
    return tuple(
        Page(
            page_id=row.page_key, file_id=f"file-{sha256[:24]}", number=row.number,
            width=row.width, height=row.height, rotation=row.rotation,
            text_source="ocr" if row.text_source == "ocr" else "native",
            needs_ocr=row.text_source == "ocr",
            lines=tuple(_line(row.page_key, raw) for raw in row.lines or ()),
        )
        for row, sha256 in rows.tuples()
    )  # fmt: skip


def _line(page_id: str, raw: dict[str, object]) -> LayoutLine:
    confidence = raw.get("confidence")
    return LayoutLine(
        line_id=str(raw.get("line_id", "")),
        page_id=page_id,
        text=str(raw.get("text", "")),
        polygon=(),  # attribution reads text only
        confidence=Decimal(confidence) if isinstance(confidence, str) else None,
    )


def _counts(found: Iterable[Attribution]) -> tuple[AttributionCount, ...]:
    counter = Counter((a.extractor_version, a.category) for a in found)
    return tuple(
        AttributionCount(extractor_version=version, category=category, count=count)
        for (version, category), count in sorted(
            counter.items(), key=lambda item: (item[0][0] or "", item[0][1])
        )
    )
