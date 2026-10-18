"""Company routes (thin): the MISV settings the BG415A export needs; admins change them."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from docuai.accounts.service import CurrentUser
from docuai.api.auth import current_user
from docuai.db.engine import db_session
from docuai.jobs.company import (
    CompanySettings,
    NotAdminError,
    company_settings,
    save_company_settings,
)

router = APIRouter(prefix="/api/company", tags=["company"])

Db = Annotated[AsyncSession, Depends(db_session)]
User = Annotated[CurrentUser, Depends(current_user)]


@router.get("/settings")
async def get_settings(db: Db, user: User) -> CompanySettings:
    return await company_settings(db, user.company_id)


@router.put("/settings")
async def put_settings(body: CompanySettings, db: Db, user: User) -> CompanySettings:
    try:
        return await save_company_settings(
            db, company_id=user.company_id, role=user.role, settings=body
        )
    except NotAdminError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="auth.admin_only") from exc
