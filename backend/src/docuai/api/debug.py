"""Developer routes (thin, admin only): the trace of a packet and error attribution (§10.2)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from docuai.accounts.service import CurrentUser
from docuai.api.auth import current_user
from docuai.api.packets import storage
from docuai.core.settings import get_settings
from docuai.db.engine import db_session
from docuai.ingest.storage import Storage
from docuai.jobs.attribution import (
    AttributionReport,
    PacketAttribution,
    company_attribution,
    packet_attribution,
)
from docuai.jobs.packets import PacketNotFoundError
from docuai.jobs.save_case import (
    CorpusPacketExistsError,
    SaveCaseRequest,
    SavedCase,
    save_test_case,
)
from docuai.jobs.store import packet_exists
from docuai.jobs.trace import PacketTrace, load_trace

router = APIRouter(prefix="/api/debug", tags=["debug"])

Db = Annotated[AsyncSession, Depends(db_session)]


def admin(user: Annotated[CurrentUser, Depends(current_user)]) -> CurrentUser:
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="auth.admin_only")
    return user


Admin = Annotated[CurrentUser, Depends(admin)]


async def _known(db: AsyncSession, user: CurrentUser, packet_id: str) -> None:
    if not await packet_exists(db, user.company_id, packet_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="packet.not_found")


@router.get("/packets/{packet_id}")
async def get_trace(packet_id: str, db: Db, user: Admin) -> PacketTrace:
    await _known(db, user, packet_id)
    return await load_trace(db, user.company_id, packet_id)


@router.get("/packets/{packet_id}/attribution")
async def get_packet_attribution(packet_id: str, db: Db, user: Admin) -> PacketAttribution:
    await _known(db, user, packet_id)
    return await packet_attribution(db, company_id=user.company_id, packet_id=packet_id)


@router.get("/attribution")
async def get_attribution(db: Db, user: Admin) -> AttributionReport:
    return await company_attribution(db, company_id=user.company_id)


@router.post("/packets/{packet_id}/test-case", status_code=status.HTTP_201_CREATED)
async def post_test_case(
    packet_id: str,
    body: SaveCaseRequest,
    db: Db,
    user: Admin,
    store: Annotated[Storage, Depends(storage)],
) -> SavedCase:
    await _known(db, user, packet_id)
    try:
        return await save_test_case(
            db, store, company_id=user.company_id, packet_id=packet_id, name=body.name,
            corpus_root=get_settings().corpus_root,
        )  # fmt: skip
    except PacketNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="packet.not_found") from exc
    except CorpusPacketExistsError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="test_case.exists") from exc
