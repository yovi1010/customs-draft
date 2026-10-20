"""Company memory in the database (draft/memory.py): loaded for every projection of the
company's packets, appended to when a user's command teaches a term. Company-scoped."""

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from docuai.db.tables import CompanyMemoryRow
from docuai.draft.commands import Command
from docuai.draft.memory import CompanyMemory, RememberedTerm, learned_package_kinds
from docuai.draft.model import ActiveDocument
from docuai.facts.observations import Observation

PACKAGE_KIND = "package_kind"


async def load_memory(db: AsyncSession, company_id: str) -> CompanyMemory:
    rows = await db.scalars(
        select(CompanyMemoryRow)
        .where(CompanyMemoryRow.company_id == company_id, CompanyMemoryRow.kind == PACKAGE_KIND)
        .order_by(CompanyMemoryRow.seq)
    )
    return CompanyMemory(
        package_kinds=tuple(RememberedTerm(printed=row.printed, code=row.value) for row in rows)
    )


async def remember(
    db: AsyncSession,
    *,
    company_id: str,
    command: Command,
    observations: Iterable[Observation],
    active: Iterable[ActiveDocument],
) -> tuple[RememberedTerm, ...]:
    """Append what the command teaches (nothing for most commands); the caller commits."""
    learned = learned_package_kinds(command, observations, active)
    for term in learned:
        db.add(
            CompanyMemoryRow(
                company_id=company_id,
                kind=PACKAGE_KIND,
                printed=term.printed,
                value=term.code,
                command_id=command.command_id,
                actor=command.actor,
            )
        )
    await db.flush()
    return learned
