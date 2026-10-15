"""Companies, users and server-side sessions. Users are created by an admin; no sign-up."""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from docuai.accounts.passwords import hash_password, verify_password
from docuai.core.settings import get_settings
from docuai.db.tables import Company, Session, User

type Role = Literal["admin", "member"]


class CurrentUser(BaseModel):
    model_config = ConfigDict(frozen=True)

    user_id: str
    company_id: str
    username: str
    role: Role
    locale: str


class IssuedSession(BaseModel):
    model_config = ConfigDict(frozen=True)

    token: str  # goes into the cookie; only its hash is stored
    expires_at: datetime
    user: CurrentUser


class UsernameTakenError(ValueError):
    pass


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:20]}"


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def _current(user: User) -> CurrentUser:
    role: Role = "admin" if user.role == "admin" else "member"
    return CurrentUser(
        user_id=user.id,
        company_id=user.company_id,
        username=user.username,
        role=role,
        locale=user.locale,
    )


async def create_company_with_admin(
    db: AsyncSession, *, company_name: str, username: str, password: str
) -> CurrentUser:
    if await db.scalar(select(User.id).where(User.username == username)) is not None:
        raise UsernameTakenError(username)
    company_id = new_id("cmp")
    db.add(Company(id=company_id, company_id=company_id, name=company_name))
    user = User(
        id=new_id("usr"),
        company_id=company_id,
        username=username,
        password_hash=await hash_password(password),
        role="admin",
    )
    db.add(user)
    await db.commit()
    return _current(user)


async def log_in(db: AsyncSession, *, username: str, password: str) -> IssuedSession | None:
    user = await db.scalar(select(User).where(User.username == username, User.is_active))
    if not await verify_password(user.password_hash if user else None, password) or user is None:
        return None
    token = secrets.token_urlsafe(32)
    expires_at = datetime.now(UTC) + timedelta(hours=get_settings().session_ttl_hours)
    db.add(
        Session(
            id=_token_hash(token),
            company_id=user.company_id,
            user_id=user.id,
            expires_at=expires_at,
        )
    )
    await db.commit()
    return IssuedSession(token=token, expires_at=expires_at, user=_current(user))


async def resolve_session(db: AsyncSession, token: str) -> CurrentUser | None:
    row = await db.execute(
        select(User)
        .join(Session, Session.user_id == User.id)
        .where(
            Session.id == _token_hash(token),
            Session.expires_at > datetime.now(UTC),
            User.is_active,
        )
    )
    user = row.scalar_one_or_none()
    return _current(user) if user else None


async def log_out(db: AsyncSession, token: str) -> None:
    await db.execute(delete(Session).where(Session.id == _token_hash(token)))
    await db.commit()
