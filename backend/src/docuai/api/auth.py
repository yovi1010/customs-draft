"""Auth routes (thin): log in, log out, who am I. Sessions live server-side."""

from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from docuai.accounts.service import CurrentUser, log_in, log_out, resolve_session
from docuai.core.settings import get_settings
from docuai.db.engine import db_session

router = APIRouter(prefix="/api/auth", tags=["auth"])

Db = Annotated[AsyncSession, Depends(db_session)]
SessionCookie = Annotated[str | None, Cookie(alias=get_settings().session_cookie_name)]


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=256)


class MeResponse(BaseModel):
    username: str
    role: str
    locale: str


def _me(user: CurrentUser) -> MeResponse:
    return MeResponse(username=user.username, role=user.role, locale=user.locale)


async def current_user(db: Db, token: SessionCookie = None) -> CurrentUser:
    """Dependency for every authenticated route."""
    user = await resolve_session(db, token) if token else None
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="auth.required")
    return user


@router.post("/login")
async def post_login(body: LoginRequest, response: Response, db: Db) -> MeResponse:
    issued = await log_in(db, username=body.username, password=body.password)
    if issued is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="auth.invalid")
    settings = get_settings()
    response.set_cookie(
        settings.session_cookie_name,
        issued.token,
        expires=issued.expires_at,
        httponly=True,
        samesite="strict",
        secure=settings.secure_cookies,
        path="/",
    )
    return _me(issued.user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def post_logout(response: Response, db: Db, token: SessionCookie = None) -> None:
    if token:
        await log_out(db, token)
    response.delete_cookie(get_settings().session_cookie_name, path="/")


@router.get("/me")
async def get_me(user: Annotated[CurrentUser, Depends(current_user)]) -> MeResponse:
    return _me(user)
