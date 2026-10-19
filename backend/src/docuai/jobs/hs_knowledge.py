"""The customs knowledge store (hs/knowledge.py) in Postgres: ``hs_passages``.

It lives in jobs, the composition root: db may only depend on core, and hs on draft.

Full-text search uses the 'simple' configuration (the rulings are in many languages) and
matches any of the query's words, ranked by cover density, so a long goods description
still finds rulings that share only some of its words. With an embedder, a second list
comes from meaning (cosine distance between multilingual vectors, so an English description
also finds German and French rulings), and the two lists are merged by reciprocal rank:
code decides the order, deterministically. Imports replace one source at a time
(tools/hs_import.py); tools/hs_embed.py then fills the vectors.
"""

from collections.abc import Iterable, Sequence

from sqlalchemy import Select, delete, func, insert, literal, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from docuai.db.tables import HsPassage
from docuai.hs.knowledge import LICENCES, Embedder, KnowledgeSource, Passage

NOTE_SOURCES: tuple[KnowledgeSource, ...] = ("legal_note", "cn_note", "wco_note")
BATCH = 2000
MIN_WORD = 3
RRF_K = 60  # reciprocal rank fusion: score = sum of 1 / (RRF_K + rank) over the lists
EMBED_CHARS = 1000  # the model reads only its first 128 tokens anyway


class PostgresKnowledge:
    def __init__(
        self, sessions: async_sessionmaker[AsyncSession], embedder: Embedder | None = None
    ) -> None:
        self._sessions = sessions
        self._embedder = embedder

    @property
    def retriever(self) -> str:
        """What decides the search results: part of a recorded lookup's key."""
        return "words" if self._embedder is None else f"words+{self._embedder.model}"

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
        """Word matches and meaning matches, merged by reciprocal rank."""
        by_words = await self._by_words(query, sources, code_prefix, limit)
        if self._embedder is None:
            return by_words
        by_meaning = await self._by_meaning(query, sources, code_prefix, limit)
        return fuse((by_words, by_meaning), limit)

    async def _by_words(
        self, query: str, sources: tuple[KnowledgeSource, ...], code_prefix: str, limit: int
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

    async def _by_meaning(
        self, query: str, sources: tuple[KnowledgeSource, ...], code_prefix: str, limit: int
    ) -> tuple[Passage, ...]:
        if self._embedder is None:
            return ()
        (vector,) = await self._embedder.embed([query])
        distance = HsPassage.embedding.cosine_distance(vector)
        statement = (
            select(HsPassage, distance)
            .where(HsPassage.source.in_(sources), HsPassage.embedding.is_not(None))
            .order_by(distance, HsPassage.id)
            .limit(limit)
        )
        if code_prefix:
            listed = literal(" ") + func.array_to_string(HsPassage.codes, " ")
            statement = statement.where(listed.like(f"% {code_prefix}%"))
        async with self._sessions() as db:
            # Keep scanning the index until enough rows pass the source filter (pgvector 0.8).
            await db.execute(text("SET LOCAL hnsw.iterative_scan = relaxed_order"))
            rows = (await db.execute(statement)).all()
        ranked = sorted(rows, key=lambda row: (row[1], row[0].id))  # relaxed order: re-sort
        return tuple(_passage(row[0]) for row in ranked)

    async def without_embedding(self, limit: int) -> list[tuple[int, str]]:
        """(id, text to embed) of passages that have no vector yet, oldest first."""
        statement = (
            select(HsPassage.id, HsPassage.title, HsPassage.text)
            .where(HsPassage.embedding.is_(None))
            .order_by(HsPassage.id)
            .limit(limit)
        )
        async with self._sessions() as db:
            rows = (await db.execute(statement)).all()
        return [(row.id, f"{row.title}. {row.text}"[:EMBED_CHARS]) for row in rows]

    async def set_embeddings(self, vectors: Sequence[tuple[int, list[float]]]) -> None:
        async with self._sessions() as db:
            await db.execute(
                update(HsPassage), [{"id": pid, "embedding": vec} for pid, vec in vectors]
            )
            await db.commit()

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


def fuse(lists: Sequence[Sequence[Passage]], limit: int) -> tuple[Passage, ...]:
    """Reciprocal rank fusion: a passage high in either list, or in both, comes first."""
    scores: dict[tuple[str, str], float] = {}
    first_seen: dict[tuple[str, str], Passage] = {}
    for found in lists:
        for rank, passage in enumerate(found, start=1):
            key = (passage.source, passage.reference)
            scores[key] = scores.get(key, 0.0) + 1.0 / (RRF_K + rank)
            first_seen.setdefault(key, passage)
    order = sorted(first_seen, key=lambda key: -scores[key])  # stable: ties keep list order
    return tuple(first_seen[key] for key in order[:limit])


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
