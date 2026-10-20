"""Company memory in Postgres: appended from a user's command, read per company, immutable."""

import pytest
from builders import obs, set_value
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from docuai.accounts.service import create_company_with_admin
from docuai.draft.memory import RememberedTerm
from docuai.draft.model import ActiveDocument
from docuai.jobs.memory import load_memory, remember

PASSWORD = "correct horse battery"
SUPER_SACK = obs("pl", "header.packages_kind", "SS6")
ACTIVE = (ActiveDocument(document_id="pl", doc_type="packing_list"),)


async def test_a_learned_term_is_remembered_for_its_company_only(db: AsyncSession) -> None:
    a = await create_company_with_admin(db, company_name="A", username="a", password=PASSWORD)
    b = await create_company_with_admin(db, company_name="B", username="b", password=PASSWORD)
    command = set_value("cmd-1", "header.packages_kind", "JB", None).model_copy(
        update={"actor": a.user_id}
    )
    learned = await remember(
        db, company_id=a.company_id, command=command, observations=(SUPER_SACK,), active=ACTIVE
    )
    await db.commit()
    assert learned == (RememberedTerm(printed="ss6", code="JB"),)
    assert (await load_memory(db, a.company_id)).package_kind("SS6") == "JB"
    assert (await load_memory(db, b.company_id)).package_kind("SS6") is None


async def test_remembered_terms_cannot_be_updated(db: AsyncSession) -> None:
    a = await create_company_with_admin(db, company_name="A", username="a", password=PASSWORD)
    command = set_value("cmd-1", "header.packages_kind", "JB", None).model_copy(
        update={"actor": a.user_id}
    )
    await remember(
        db, company_id=a.company_id, command=command, observations=(SUPER_SACK,), active=ACTIVE
    )
    await db.commit()
    with pytest.raises(DBAPIError, match="immutable"):
        await db.execute(text("UPDATE company_memory SET value = 'BG'"))
