"""Schema v1 and auth against Postgres (`uv run poe test-db`)."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from docuai.accounts.service import (
    UsernameTakenError,
    create_company_with_admin,
    log_in,
    log_out,
    resolve_session,
)
from docuai.db.tables import Base, Session, User

PASSWORD = "correct horse battery"
# Public customs knowledge, the same for every company (db/tables.py): no tenant data.
SHARED_TABLES = {"hs_passages"}


async def test_every_table_has_company_id(db: AsyncSession) -> None:
    rows = await db.execute(
        text(
            "SELECT table_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND column_name = 'company_id'"
        )
    )
    with_company = {row[0] for row in rows}
    tenant_tables = {t.name for t in Base.metadata.sorted_tables} - SHARED_TABLES
    assert tenant_tables <= with_company
    assert not SHARED_TABLES & with_company


async def test_admin_can_log_in_and_sessions_resolve(db: AsyncSession) -> None:
    admin = await create_company_with_admin(
        db, company_name="Acme Customs", username="broker", password=PASSWORD
    )
    issued = await log_in(db, username="broker", password=PASSWORD)
    assert issued is not None
    assert issued.user == admin
    stored = await db.scalar(select(Session.id))
    assert stored != issued.token  # only the hash is stored
    assert await resolve_session(db, issued.token) == admin
    await log_out(db, issued.token)
    assert await resolve_session(db, issued.token) is None


async def test_wrong_password_unknown_user_and_inactive_user_fail(db: AsyncSession) -> None:
    await create_company_with_admin(db, company_name="A", username="broker", password=PASSWORD)
    assert await log_in(db, username="broker", password="wrong password!") is None
    assert await log_in(db, username="nobody", password=PASSWORD) is None
    await db.execute(update(User).values(is_active=False))
    await db.commit()
    assert await log_in(db, username="broker", password=PASSWORD) is None


async def test_expired_sessions_do_not_resolve(db: AsyncSession) -> None:
    await create_company_with_admin(db, company_name="A", username="broker", password=PASSWORD)
    issued = await log_in(db, username="broker", password=PASSWORD)
    assert issued is not None
    await db.execute(update(Session).values(expires_at=datetime.now(UTC) - timedelta(minutes=1)))
    await db.commit()
    assert await resolve_session(db, issued.token) is None


async def test_usernames_are_unique(db: AsyncSession) -> None:
    await create_company_with_admin(db, company_name="A", username="broker", password=PASSWORD)
    with pytest.raises(UsernameTakenError):
        await create_company_with_admin(db, company_name="B", username="broker", password=PASSWORD)


async def test_command_actor_must_be_user_or_system(db: AsyncSession) -> None:
    admin = await create_company_with_admin(db, company_name="A", username="b", password=PASSWORD)
    await db.execute(
        text(
            "INSERT INTO packets (id, company_id, name, created_by, delete_after) "
            "VALUES ('pkt-1', :c, 'p', :u, now())"
        ),
        {"c": admin.company_id, "u": admin.user_id},
    )
    with pytest.raises(IntegrityError, match="ck_commands_actor"):
        await db.execute(
            text(
                "INSERT INTO commands (id, company_id, packet_id, actor, kind, target, payload) "
                "VALUES ('cmd-1', :c, 'pkt-1', 'reviewer', 'SetValue', 'header.incoterm', '{}')"
            ),
            {"c": admin.company_id},
        )


async def test_observations_cannot_be_updated(db: AsyncSession) -> None:
    admin = await create_company_with_admin(db, company_name="A", username="b", password=PASSWORD)
    params = {"c": admin.company_id, "u": admin.user_id}
    await db.execute(
        text(
            "INSERT INTO packets (id, company_id, name, created_by, delete_after) "
            "VALUES ('pkt-1', :c, 'p', :u, now())"
        ),
        params,
    )
    await db.execute(
        text(
            "INSERT INTO observations (id, company_id, packet_id, document_id, field_key, "
            "extractor_version, payload) VALUES ('obs-1', :c, 'pkt-1', 'd', 'header.incoterm', "
            "'v1', '{}')"
        ),
        {"c": admin.company_id},
    )
    await db.commit()
    with pytest.raises(DBAPIError, match="immutable"):
        await db.execute(text("UPDATE observations SET field_key = 'header.incoterm_place'"))
