"""Developer routes (thin, admin only): the trace of a packet (ARCHITECTURE.md §10.2)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from docuai.accounts.service import CurrentUser
from docuai.api.auth import current_user
from docuai.db.engine import db_session
from docuai.jobs.store import packet_exists
from docuai.jobs.trace import PacketTrace, load_trace

router = APIRouter(prefix="/api/debug", tags=["debug"])

Db = Annotated[AsyncSession, Depends(db_session)]
User = Annotated[CurrentUser, Depends(current_user)]


@router.get("/packets/{packet_id}")
async def get_trace(packet_id: str, db: Db, user: User) -> PacketTrace:
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="auth.admin_only")
    if not await packet_exists(db, user.company_id, packet_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="packet.not_found")
    return await load_trace(db, user.company_id, packet_id)
