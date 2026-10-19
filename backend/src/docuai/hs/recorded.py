"""The knowledge store as the HS suggester sees it (ARCHITECTURE.md §10, §17.2).

Two things on top of the store: sources switched off in config are never searched or
shown, and every lookup is recorded like a provider call, so a corpus run replays the
same passages without the database. A search is keyed by its retriever too (words, or
words plus an embedding model), so changing the retriever never replays stale results.
In the app the recorder is the company's stage cache; after re-importing a source, its
cached lookups are stale until cleared.
"""

from collections.abc import Awaitable, Callable

from pydantic import JsonValue, TypeAdapter

from docuai.core.recording import Recorder, RecordingMode, recorded_call
from docuai.core.retry import ProviderError
from docuai.hs.knowledge import KnowledgeSearch, KnowledgeSource, Passage

_PASSAGES = TypeAdapter(tuple[Passage, ...])


class RecordedKnowledge:
    def __init__(
        self,
        store: KnowledgeSearch | None,
        recorder: Recorder,
        mode: RecordingMode,
        sources_off: frozenset[str] = frozenset(),
        retriever: str = "words",
    ) -> None:
        self._store = store
        self._retriever = retriever  # how the store ranks (words, or words + a model)
        self._recorder = recorder
        self._mode = mode
        self._off = sources_off

    async def search(
        self,
        query: str,
        *,
        sources: tuple[KnowledgeSource, ...],
        code_prefix: str = "",
        limit: int = 10,
    ) -> tuple[Passage, ...]:
        kept = tuple(s for s in sources if s not in self._off)
        if not kept:
            return ()
        request: dict[str, JsonValue] = {
            "op": "search", "retriever": self._retriever, "query": query, "sources": list(kept),
            "code_prefix": code_prefix, "limit": limit,
        }  # fmt: skip

        def call(store: KnowledgeSearch) -> Awaitable[tuple[Passage, ...]]:
            return store.search(query, sources=kept, code_prefix=code_prefix, limit=limit)

        return await self._recorded(request, call)

    async def notes_for(self, code: str) -> tuple[Passage, ...]:
        request: dict[str, JsonValue] = {"op": "notes_for", "code": code}
        found = await self._recorded(request, lambda store: store.notes_for(code))
        return tuple(p for p in found if p.source not in self._off)

    async def _recorded(
        self,
        request: dict[str, JsonValue],
        call: Callable[[KnowledgeSearch], Awaitable[tuple[Passage, ...]]],
    ) -> tuple[Passage, ...]:
        async def live() -> JsonValue:
            if self._store is None:
                raise ProviderError("no knowledge store configured")
            dumped: JsonValue = _PASSAGES.dump_python(await call(self._store), mode="json")
            return dumped

        raw = await recorded_call(
            self._recorder, self._mode, kind="knowledge", request=request, call=live
        )
        return _PASSAGES.validate_python(raw)
