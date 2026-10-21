"""Exports of a packet (ARCHITECTURE.md §5.3, §11): readiness, and the files themselves.

PDF, Excel and BG415A XML are always available: DocuAI is a helper, not a gate. The XML is
written with what is known; readiness says whether it is complete (no gaps, XSD-valid) and
otherwise lists each gap with where to fix it and the XSD errors, as information for the
export dialog. MISV rejects an incomplete file, so the dialog says so. The company's MISV
settings complete the export profile. Without an LRN from the user, a proposed one is used:
the packet's date and id, so it is stable and unique per packet.
"""

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy.ext.asyncio import AsyncSession

from docuai.draft.model import DraftState
from docuai.export.bg415a.preview import XmlPreview, build_preview
from docuai.export.bg415a.validator import validation_errors
from docuai.export.bg415a.writer import write_bg415a
from docuai.export.declaration import (
    Declaration,
    ExportGap,
    ExportProfile,
    ExportRequest,
    build_declaration,
    default_profile,
)
from docuai.export.excel import write_excel
from docuai.export.pdf import write_pdf
from docuai.export.summary import Locale, summarize
from docuai.jobs.company import CompanySettings, company_settings
from docuai.jobs.packets import view_packet
from docuai.jobs.store import PacketSummary

type ExportKind = Literal["xml", "xlsx", "pdf"]

MEDIA_TYPES: dict[str, str] = {
    "xml": "application/xml",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
}


class ExportReadiness(BaseModel):
    model_config = ConfigDict(frozen=True)

    xml_complete: bool  # no gaps and XSD-valid: MISV can take it as it is
    lrn: str  # the one used: the user's, or the proposed one
    gaps: tuple[ExportGap, ...]
    xsd_errors: tuple[str, ...]
    open_findings: int


class ExportFile(BaseModel):
    model_config = ConfigDict(frozen=True)

    filename: str
    media_type: str
    content: bytes


def proposed_lrn(packet: PacketSummary) -> str:
    """e.g. 261018DAI3F2A9C41B7: date (yymmdd), "DAI", 10 characters of the packet id."""
    tail = packet.packet_id.removeprefix("pkt-").upper()[:10]
    return f"{packet.created_at:%y%m%d}DAI{tail}"


def profile_for(settings: CompanySettings) -> ExportProfile:
    return default_profile().model_copy(update=settings.model_dump(exclude_none=True))


async def _build(
    db: AsyncSession, company_id: str, packet_id: str, lrn: str | None
) -> tuple[DraftState, Declaration, tuple[ExportGap, ...], int]:
    view = await view_packet(db, company_id=company_id, packet_id=packet_id)
    profile = profile_for(await company_settings(db, company_id))
    request = ExportRequest(lrn=lrn or proposed_lrn(view.packet), prepared_at=datetime.now(UTC))
    declaration, gaps = build_declaration(view.state, profile, request)
    open_findings = sum(1 for f in view.state.findings if not f.accepted)
    return view.state, declaration, gaps, open_findings


async def _declaration(
    db: AsyncSession, company_id: str, packet_id: str, lrn: str | None
) -> tuple[ExportReadiness, bytes]:
    _, declaration, gaps, open_findings = await _build(db, company_id, packet_id, lrn)
    xml = write_bg415a(declaration, gaps)
    errors = validation_errors(xml)
    readiness = ExportReadiness(
        xml_complete=not gaps and not errors,
        lrn=declaration.lrn or "",
        gaps=gaps,
        xsd_errors=errors,
        open_findings=open_findings,
    )
    return readiness, xml


async def export_preview(
    db: AsyncSession, *, company_id: str, packet_id: str, lrn: str | None
) -> XmlPreview:
    """The XML as rows to review, built exactly as the download would be."""
    state, declaration, gaps, _ = await _build(db, company_id, packet_id, lrn)
    return build_preview(state, declaration, gaps)


async def export_readiness(
    db: AsyncSession, *, company_id: str, packet_id: str, lrn: str | None
) -> ExportReadiness:
    readiness, _ = await _declaration(db, company_id, packet_id, lrn)
    return readiness


async def export_file(
    db: AsyncSession,
    *,
    company_id: str,
    packet_id: str,
    kind: ExportKind,
    locale: Locale,
    lrn: str | None,
) -> ExportFile:
    name = f"{packet_id}.{kind}"
    if kind == "xml":
        _, xml = await _declaration(db, company_id, packet_id, lrn)
        return ExportFile(filename=name, media_type=MEDIA_TYPES[kind], content=xml)
    view = await view_packet(db, company_id=company_id, packet_id=packet_id)
    summary = summarize(view.state, locale, view.preparation)
    content = write_excel(summary) if kind == "xlsx" else write_pdf(summary, locale)
    return ExportFile(filename=name, media_type=MEDIA_TYPES[kind], content=content)
