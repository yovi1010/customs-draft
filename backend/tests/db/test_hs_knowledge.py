"""The HS knowledge store: replaced per source, searched by words and codes, notes by code."""

from datetime import date

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from docuai.hs.knowledge import KnowledgeSource, Passage
from docuai.jobs.hs_knowledge import PostgresKnowledge


def passage(source: KnowledgeSource, reference: str, codes: tuple[str, ...], text: str) -> Passage:
    return Passage(
        source=source, reference=reference, codes=codes, language="en", title=reference,
        text=text, valid_from=date(2024, 1, 1) if source == "bti" else None,
    )  # fmt: skip


NOTES = (
    passage("legal_note", "Section XIII notes", ("68", "69", "70"), "Articles of stone, plaster."),
    passage("legal_note", "Chapter 68 notes", ("68",), "This chapter does not cover ..."),
    passage("wco_note", "WCO EN 68.06", ("6806",), "Exfoliated vermiculite, expanded perlite."),
    passage("cn_note", "CN EN 68062090", ("68062090",), "Expanded perlite used as filter aid."),
    passage("wco_note", "WCO EN 39.04", ("3904",), "Polymers of vinyl chloride."),
)
RULINGS = (
    passage("bti", "BTI A", ("6806209000",), "Expanded perlite powder for filtering beer."),
    passage("bti", "BTI B", ("3802900090",), "Natural perlite for filtering liquids."),
    passage("bti", "BTI C", ("8421392590",), "Air filter assembly."),
)


async def store(engine: AsyncEngine) -> PostgresKnowledge:
    knowledge = PostgresKnowledge(async_sessionmaker(engine, class_=AsyncSession))
    for source in ("legal_note", "wco_note", "cn_note"):
        await knowledge.replace_source(source, (p for p in NOTES if p.source == source))
    assert await knowledge.replace_source("bti", RULINGS) == 3
    return knowledge


async def test_all_words_rank_first_and_any_word_fills_up(engine: AsyncEngine) -> None:
    knowledge = await store(engine)
    found = await knowledge.search("expanded perlite filter", sources=("bti",), limit=3)
    assert [p.reference for p in found][:1] == ["BTI A"]  # all three words... or most of them
    assert {p.reference for p in found} == {"BTI A", "BTI B", "BTI C"}
    under = await knowledge.search("perlite", sources=("bti",), code_prefix="6806")
    assert [p.reference for p in under] == ["BTI A"]
    assert await knowledge.search("a an", sources=("bti",)) == ()  # no word long enough


async def test_notes_for_a_code_run_from_section_to_subheading(engine: AsyncEngine) -> None:
    knowledge = await store(engine)
    notes = await knowledge.notes_for("6806209000")
    assert [p.reference for p in notes] == [
        "Chapter 68 notes", "Section XIII notes", "WCO EN 68.06", "CN EN 68062090",
    ]  # fmt: skip


async def test_replacing_a_source_leaves_the_others(engine: AsyncEngine) -> None:
    knowledge = await store(engine)
    await knowledge.replace_source("bti", ())
    assert await knowledge.search("perlite", sources=("bti",)) == ()
    assert await knowledge.search("perlite", sources=("wco_note", "cn_note"))
