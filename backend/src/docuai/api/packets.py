"""Packet routes (thin): upload, list, view, append a command."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Response, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from docuai.accounts.service import CurrentUser
from docuai.api.auth import current_user
from docuai.core.settings import get_settings
from docuai.db.engine import db_session
from docuai.ingest.storage import Storage
from docuai.jobs.events import packet_event_stream
from docuai.jobs.packets import (
    CommandRequest,
    PacketNotFoundError,
    PacketView,
    apply_command,
    create_from_upload,
    read_file,
    view_packet,
)
from docuai.jobs.providers import build_storage
from docuai.jobs.store import PacketSummary, list_packets, packet_exists

router = APIRouter(prefix="/api/packets", tags=["packets"])

Db = Annotated[AsyncSession, Depends(db_session)]
User = Annotated[CurrentUser, Depends(current_user)]


def storage() -> Storage:
    return build_storage(get_settings())


class PacketCreated(BaseModel):
    packet_id: str


@router.post("", status_code=status.HTTP_201_CREATED)
async def post_packet(
    files: list[UploadFile], db: Db, user: User, store: Annotated[Storage, Depends(storage)]
) -> PacketCreated:
    if not files:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="packet.no_files")
    contents = [(f.filename or "file", await f.read()) for f in files]
    packet_id = await create_from_upload(
        db, store, company_id=user.company_id, user_id=user.user_id, files=contents
    )
    return PacketCreated(packet_id=packet_id)


@router.get("")
async def get_packets(db: Db, user: User) -> list[PacketSummary]:
    return list(await list_packets(db, user.company_id))


@router.get("/{packet_id}")
async def get_packet(packet_id: str, db: Db, user: User) -> PacketView:
    try:
        return await view_packet(db, company_id=user.company_id, packet_id=packet_id)
    except PacketNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="packet.not_found") from exc


@router.get("/{packet_id}/events", response_class=StreamingResponse)
async def packet_events(packet_id: str, db: Db, user: User) -> StreamingResponse:
    """Server-sent events: `draft.updated` whenever the packet's draft changes."""
    if not await packet_exists(db, user.company_id, packet_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="packet.not_found")
    return StreamingResponse(
        packet_event_stream(user.company_id, packet_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/{packet_id}/commands")
async def post_command(packet_id: str, body: CommandRequest, db: Db, user: User) -> PacketView:
    try:
        return await apply_command(
            db, company_id=user.company_id, user_id=user.user_id, packet_id=packet_id, request=body
        )
    except PacketNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="packet.not_found") from exc
    except (ValidationError, ValueError) as exc:
        invalid = status.HTTP_422_UNPROCESSABLE_CONTENT
        raise HTTPException(invalid, detail="command.invalid") from exc


Sha256 = Annotated[str, Path(pattern=r"^[0-9a-f]{64}$")]


@router.get(
    "/{packet_id}/files/{sha256}",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}, "image/png": {}, "image/jpeg": {}}}},
)
async def get_file(
    packet_id: str, sha256: Sha256, db: Db, user: User, store: Annotated[Storage, Depends(storage)]
) -> Response:
    try:
        found = await read_file(
            db, store, company_id=user.company_id, packet_id=packet_id, sha256=sha256
        )
    except PacketNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="file.not_found") from exc
    return Response(
        content=found.data,
        media_type=found.media_type,
        headers={"Cache-Control": "private, max-age=86400", "X-Content-Type-Options": "nosniff"},
    )
