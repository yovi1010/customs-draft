"""Export routes (thin): readiness, the XML preview and the files (PDF, Excel, BG415A XML)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from docuai.accounts.service import CurrentUser
from docuai.api.auth import current_user
from docuai.db.engine import db_session
from docuai.export.bg415a.preview import XmlPreview
from docuai.export.summary import Locale
from docuai.jobs.exports import (
    ExportKind,
    ExportReadiness,
    export_file,
    export_preview,
    export_readiness,
)
from docuai.jobs.packets import PacketNotFoundError

router = APIRouter(prefix="/api/packets", tags=["exports"])

Db = Annotated[AsyncSession, Depends(db_session)]
User = Annotated[CurrentUser, Depends(current_user)]
Lrn = Annotated[str | None, Query(max_length=22)]


@router.get("/{packet_id}/export")
async def get_readiness(packet_id: str, db: Db, user: User, lrn: Lrn = None) -> ExportReadiness:
    try:
        return await export_readiness(db, company_id=user.company_id, packet_id=packet_id, lrn=lrn)
    except PacketNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="packet.not_found") from exc


@router.get("/{packet_id}/export/preview")
async def get_preview(packet_id: str, db: Db, user: User, lrn: Lrn = None) -> XmlPreview:
    """The BG415A XML as rows to review; declared before ``/export/{kind}``, which it'd match."""
    try:
        return await export_preview(db, company_id=user.company_id, packet_id=packet_id, lrn=lrn)
    except PacketNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="packet.not_found") from exc


@router.get(
    "/{packet_id}/export/{kind}",
    response_class=Response,
    responses={200: {"content": {"application/xml": {}, "application/pdf": {}}}},
)
async def get_export(
    packet_id: str, kind: ExportKind, db: Db, user: User, locale: Locale = "bg", lrn: Lrn = None
) -> Response:
    try:
        file = await export_file(
            db, company_id=user.company_id, packet_id=packet_id, kind=kind, locale=locale, lrn=lrn
        )
    except PacketNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="packet.not_found") from exc
    disposition = f'attachment; filename="{file.filename}"'
    return Response(
        file.content, media_type=file.media_type, headers={"Content-Disposition": disposition}
    )
