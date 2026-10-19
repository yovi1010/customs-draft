"""Exports of a packet (ARCHITECTURE.md §5.3, §11): readiness, and the files themselves.

PDF and Excel are always available. BG415A XML is available when the declaration has no
gaps and validates against the XSD; otherwise readiness lists each gap with where to fix
it, for the export dialog. The company's MISV settings complete the export profile.
Without an LRN from the user, a proposed one is used: the packet's date and id, so it is
stable and unique per packet.
"""

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy.ext.asyncio import AsyncSession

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

    xml_available: bool
    lrn: str  # the one used: the user's, or the proposed one
    gaps: tuple[ExportGap, ...]
    xsd_errors: tuple[str, ...]
    open_findings: int


class ExportFile(BaseModel):
    model_config = ConfigDict(frozen=True)

    filename: str
    media_type: str
    content: bytes


class ExportNotReadyError(ValueError):
    def __init__(self, readiness: ExportReadiness) -> None:
        super().__init__("export.not_ready")
        self.readiness = readiness


def proposed_lrn(packet: PacketSummary) -> str:
    """e.g. 261018DAI3F2A9C41B7: date (yymmdd), "DAI", 10 characters of the packet id."""
    tail = packet.packet_id.removeprefix("pkt-").upper()[:10]
    return f"{packet.created_at:%y%m%d}DAI{tail}"


def profile_for(settings: CompanySettings) -> ExportProfile:
    return default_profile().model_copy(update=settings.model_dump(exclude_none=True))


async def _declaration(
    db: AsyncSession, company_id: str, packet_id: str, lrn: str | None
) -> tuple[ExportReadiness, Declaration | None, bytes | None]:
    view = await view_packet(db, company_id=company_id, packet_id=packet_id)
    profile = profile_for(await company_settings(db, company_id))
    used = lrn or proposed_lrn(view.packet)
    request = ExportRequest(lrn=used, prepared_at=datetime.now(UTC))
    declaration, gaps = build_declaration(view.state, profile, request)
    xml = write_bg415a(declaration) if declaration is not None else None
    errors = validation_errors(xml) if xml is not None else ()
    readiness = ExportReadiness(
        xml_available=xml is not None and not errors,
        lrn=used,
        gaps=gaps,
        xsd_errors=errors,
        open_findings=sum(1 for f in view.state.findings if not f.accepted),
    )
    return readiness, declaration, xml


async def export_readiness(
    db: AsyncSession, *, company_id: str, packet_id: str, lrn: str | None
) -> ExportReadiness:
    readiness, _, _ = await _declaration(db, company_id, packet_id, lrn)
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
        readiness, _, xml = await _declaration(db, company_id, packet_id, lrn)
        if not readiness.xml_available or xml is None:
            raise ExportNotReadyError(readiness)
        return ExportFile(filename=name, media_type=MEDIA_TYPES[kind], content=xml)
    view = await view_packet(db, company_id=company_id, packet_id=packet_id)
    summary = summarize(view.state, locale, view.preparation)
    content = write_excel(summary) if kind == "xlsx" else write_pdf(summary, locale)
    return ExportFile(filename=name, media_type=MEDIA_TYPES[kind], content=content)
