"""The knowledge store as the suggester sees it: recorded lookups, switched-off sources."""

from pathlib import Path

import pytest

from docuai.core.recording import FileRecorder, RecordingMissingError, RecordingMode
from docuai.hs.knowledge import KnowledgeSource, Passage
from docuai.hs.recorded import RecordedKnowledge


def passage(source: KnowledgeSource, reference: str) -> Passage:
    return Passage(
        source=source, reference=reference, codes=("6806",), language="en", title=reference,
        text="text",
    )  # fmt: skip


class Store:
    def __init__(self) -> None:
        self.searched: list[tuple[KnowledgeSource, ...]] = []

    async def search(
        self,
        query: str,
        *,
        sources: tuple[KnowledgeSource, ...],
        code_prefix: str = "",
        limit: int = 10,
    ) -> tuple[Passage, ...]:
        self.searched.append(sources)
        return tuple(passage(s, f"{s} hit") for s in sources)

    async def notes_for(self, code: str) -> tuple[Passage, ...]:
        return (passage("legal_note", "Chapter 68"), passage("wco_note", "WCO EN 68.06"))


async def test_a_live_lookup_is_recorded_and_replays_without_the_store(tmp_path: Path) -> None:
    store = Store()
    live = RecordedKnowledge(store, FileRecorder(tmp_path), RecordingMode.LIVE)
    found = await live.search("perlite", sources=("bti",), limit=3)
    replay = RecordedKnowledge(None, FileRecorder(tmp_path), RecordingMode.REPLAY)
    assert await replay.search("perlite", sources=("bti",), limit=3) == found
    assert store.searched == [("bti",)]
    with pytest.raises(RecordingMissingError):
        await replay.search("valve", sources=("bti",), limit=3)


async def test_switched_off_sources_are_never_searched_or_shown(tmp_path: Path) -> None:
    store = Store()
    knowledge = RecordedKnowledge(
        store, FileRecorder(tmp_path), RecordingMode.LIVE, frozenset({"wco_note"})
    )
    notes = await knowledge.search("perlite", sources=("legal_note", "wco_note"))
    assert [p.source for p in notes] == ["legal_note"]
    assert await knowledge.search("perlite", sources=("wco_note",)) == ()
    assert [p.reference for p in await knowledge.notes_for("680620")] == ["Chapter 68"]
    assert store.searched == [("legal_note",)]
