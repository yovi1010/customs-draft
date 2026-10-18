"""The customs knowledge store (hs/knowledge.py) in Postgres: ``hs_passages``.

It lives in jobs, the composition root: db may only depend on core, and hs on draft.

Full-text search uses the 'simple' configuration (the rulings are in many languages) and
matches any of the query's words, ranked by cover density, so a long goods description
still finds rulings that share only some of its words. Imports replace one source at a
time (tools/hs_import.py).
"""

from collections.abc import Iterable, Sequence

from sqlalchemy import Select, delete, func, insert, literal, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from docuai.db.tables import HsPassage
from docuai.hs.knowledge import LICENCES, KnowledgeSource, Passage

NOTE_SOURCES: tuple[KnowledgeSource, ...] = ("legal_note", "cn_note", "wco_note")
BATCH = 2000
MIN_WORD = 3


class PostgresKnowledge:
    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def replace_source(self, source: KnowledgeSource, passages: Iterable[Passage]) -> int:
        """Delete the source's passages and insert these; returns how many were written."""
        written = 0
        async with self._sessions() as db:
            await db.execute(delete(HsPassage).where(HsPassage.source == source))
            batch: list[dict[str, object]] = []
            for passage in passages:
                batch.append(_row(passage))
                if len(batch) == BATCH:
                    await db.execute(insert(HsPassage), batch)
                    written, batch = written + len(batch), []
            if batch:
                await db.execute(insert(HsPassage), batch)
                written += len(batch)
            await db.commit()
        return written

    async def search(
        self,
        query: str,
        *,
        sources: tuple[KnowledgeSource, ...],
        code_prefix: str = "",
        limit: int = 10,
    ) -> tuple[Passage, ...]:
        """Passages with all the query's words first; any of them only when that finds too few."""
        words = _words(query)
        found: list[Passage] = []
        for joiner in (" & ", " | ") if len(words) > 1 else (" | ",):
            if len(found) >= limit or not words:
                break
            more = await self._matching(joiner.join(words), sources, code_prefix, limit)
            found += [p for p in more if p not in found]
        return tuple(found[:limit])

    async def _matching(
        self, tsquery_text: str, sources: tuple[KnowledgeSource, ...], code_prefix: str, limit: int
    ) -> tuple[Passage, ...]:
        tsquery = func.to_tsquery("simple", tsquery_text)
        statement = (
            select(HsPassage)
            .where(HsPassage.source.in_(sources), HsPassage.search.op("@@")(tsquery))
            .order_by(func.ts_rank_cd(HsPassage.search, tsquery).desc(), HsPassage.id)
            .limit(limit)
        )
        if code_prefix:
            listed = literal(" ") + func.array_to_string(HsPassage.codes, " ")
            statement = statement.where(listed.like(f"% {code_prefix}%"))
        return await self._passages(statement)

    async def notes_for(self, code: str) -> tuple[Passage, ...]:
        digits = "".join(ch for ch in code if ch.isdigit())
        prefixes = [digits[:n] for n in range(2, len(digits) + 1)]
        statement = select(HsPassage).where(
            HsPassage.source.in_(NOTE_SOURCES), HsPassage.codes.overlap(prefixes)
        )
        found = await self._passages(statement)
        return tuple(
            sorted(found, key=lambda p: (min(len(c) for c in p.codes), p.source, p.reference))
        )

    async def _passages(self, statement: Select[HsPassage]) -> tuple[Passage, ...]:
        async with self._sessions() as db:
            rows = (await db.scalars(statement)).all()
        return tuple(_passage(row) for row in rows)


def _words(query: str) -> list[str]:
    """Lower-case words of letters and digits, at least MIN_WORD long, each once."""
    cleaned = "".join(ch.lower() if ch.isalnum() else " " for ch in query)
    return list(dict.fromkeys(w for w in cleaned.split() if len(w) >= MIN_WORD))


def _row(passage: Passage) -> dict[str, object]:
    return {
        "source": passage.source, "reference": passage.reference, "codes": list(passage.codes),
        "language": passage.language, "title": passage.title, "text": passage.text,
        "licence": LICENCES[passage.source], "valid_from": passage.valid_from,
        "valid_to": passage.valid_to,
    }  # fmt: skip


def _passage(row: HsPassage) -> Passage:
    source: KnowledgeSource = _source(row.source)
    return Passage(
        source=source, reference=row.reference, codes=tuple(row.codes), language=row.language,
        title=row.title, text=row.text, valid_from=row.valid_from, valid_to=row.valid_to,
    )  # fmt: skip


def _source(value: str) -> KnowledgeSource:
    for source in LICENCES:
        if source == value:
            return source
    raise ValueError(f"unknown knowledge source {value!r}")


def codes_of(values: Sequence[str]) -> tuple[str, ...]:
    """Digits of each code, empty ones dropped, each once."""
    digits = ("".join(ch for ch in value if ch.isdigit()) for value in values)
    return tuple(dict.fromkeys(d for d in digits if d))
