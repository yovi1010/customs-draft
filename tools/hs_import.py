"""Import the HS knowledge from the old repo into hs_passages (docs/porting.md, §17.2).

Reads, never writes, ``../customs_automation``:
- ``src/customs_assistant/data/hs_notes/customs_hierarchy.json``: section and chapter legal
  notes, WCO explanatory notes (general, heading, subheading). The file stores a chapter
  in several overlapping records; they are merged, the fullest text winning.
- ``src/customs_assistant/data/cn_notes/cn_notes_parsed.json``: CN explanatory notes.
- ``data/bti.duckdb``: BTI rulings, valid ones plus those that ended in the last 5 years.
  The holder's name and address are not imported.

    uv run poe hs-import                          # all sources
    uv run poe hs-import --source bti --old-repo ../customs_automation
"""

import argparse
import asyncio
import json
import sys
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from docuai.db.engine import get_sessionmaker
from docuai.hs.knowledge import KnowledgeSource, Passage
from docuai.jobs.hs_knowledge import PostgresKnowledge, codes_of

ROOT = Path(__file__).resolve().parent.parent
OLD_DATA = Path("src") / "customs_assistant" / "data"
BTI_YEARS = 5
TITLE = 200
TITLE_WORDS = 15


class _Subheading(BaseModel):
    model_config = ConfigDict(extra="ignore")
    code: str = ""
    description: str = ""
    content: str = ""


class _Heading(BaseModel):
    model_config = ConfigDict(extra="ignore")
    code: str = ""
    description: str = ""
    explanatory_notes: str = ""
    subheadings: list[_Subheading] = []


class _Chapter(BaseModel):
    model_config = ConfigDict(extra="ignore")
    number: str
    title: str = ""
    legal_notes: str = ""
    explanatory_notes: str = ""
    headings: list[_Heading] = []


class _Section(BaseModel):
    model_config = ConfigDict(extra="ignore")
    roman_id: str
    title: str = ""
    legal_notes: str = ""
    explanatory_notes: str = ""
    chapters: list[_Chapter] = []


def _longest(values: list[str]) -> str:
    return max(values, key=len, default="").strip()


def _title(values: list[str]) -> str:
    short = min((v.strip() for v in values if v.strip()), key=len, default="")
    return short[:TITLE]


def hierarchy_passages(path: Path) -> Iterator[Passage]:
    records = [_Section.model_validate(r) for r in json.loads(path.read_text("utf-8"))]
    sections: dict[str, list[_Section]] = {}
    chapters: dict[str, list[_Chapter]] = {}
    for record in records:
        sections.setdefault(record.roman_id, []).append(record)
        for chapter in record.chapters:
            chapters.setdefault(chapter.number.zfill(2), []).append(chapter)
    for roman, parts in sections.items():
        codes = tuple(sorted({c.number.zfill(2) for p in parts for c in p.chapters}))
        title = f"Section {roman}: {_title([p.title for p in parts])}"
        yield from _note(
            "legal_note",
            f"Section {roman} notes",
            codes,
            title,
            _longest([p.legal_notes for p in parts]),
        )
        yield from _note(
            "wco_note",
            f"WCO EN Section {roman}",
            codes,
            title,
            _longest([p.explanatory_notes for p in parts]),
        )
    for number, merged in sorted(chapters.items()):
        title = f"Chapter {number}: {_title([p.title for p in merged])}"
        general = _longest([p.explanatory_notes for p in merged]) or _longest(
            [p.title for p in merged if len(p.title) > TITLE]
        )
        yield from _note(
            "legal_note",
            f"Chapter {number} notes",
            (number,),
            title,
            _longest([p.legal_notes for p in merged]),
        )
        yield from _note("wco_note", f"WCO EN Chapter {number}", (number,), title, general)
        yield from _headings([h for p in merged for h in p.headings])


def _headings(headings: list[_Heading]) -> Iterator[Passage]:
    by_code: dict[str, list[_Heading]] = {}
    for heading in headings:
        by_code.setdefault("".join(ch for ch in heading.code if ch.isdigit()), []).append(heading)
    for code, parts in sorted(by_code.items()):
        if not code:
            continue
        title = f"{code[:2]}.{code[2:]} {_title([p.description for p in parts])}"
        yield from _note(
            "wco_note",
            f"WCO EN {code[:2]}.{code[2:]}",
            (code,),
            title,
            _longest([p.explanatory_notes for p in parts]),
        )
        subs: dict[str, list[_Subheading]] = {}
        for sub in (s for p in parts for s in p.subheadings):
            subs.setdefault("".join(ch for ch in sub.code if ch.isdigit()), []).append(sub)
        for sub_code, sub_parts in sorted(subs.items()):
            label = f"{sub_code[:4]}.{sub_code[4:]}"
            sub_title = f"{label} {_title([s.description for s in sub_parts])}"
            yield from _note(
                "wco_note",
                f"WCO EN subheading {label}",
                (sub_code,),
                sub_title,
                _longest([s.content for s in sub_parts]),
            )


def _note(
    source: KnowledgeSource, reference: str, codes: tuple[str, ...], title: str, text: str
) -> Iterator[Passage]:
    if text and codes:
        yield Passage(
            source=source, reference=reference, codes=codes, language="en", title=title, text=text
        )


class _CnNote(BaseModel):
    model_config = ConfigDict(extra="ignore")
    codes: str
    note: str


def cn_passages(path: Path) -> Iterator[Passage]:
    raw: dict[str, list[dict[str, str]]] = json.loads(path.read_text("utf-8"))
    for key, entries in raw.items():
        notes = [_CnNote.model_validate(e) for e in entries]
        for index, note in enumerate(notes, start=1):
            codes = codes_of([key])
            if not codes or _is_title(note.note):
                continue
            suffix = f" ({index})" if len(notes) > 1 else ""
            yield Passage(
                source="cn_note", reference=f"CN EN {note.codes}{suffix}"[:200], codes=codes,
                language="en", title=f"CN {note.codes}"[:TITLE], text=note.note.strip(),
            )  # fmt: skip


def _is_title(text: str) -> bool:
    """Heading titles and the document header: short and without a closing full stop."""
    return len(text.split()) < TITLE_WORDS and not text.rstrip().endswith(".")


def bti_passages(path: Path, today: date) -> Iterator[Passage]:
    import duckdb  # dev-only dependency: the import tool reads the old repo's database

    cutoff = today - timedelta(days=365 * BTI_YEARS)
    con = duckdb.connect(str(path), read_only=True)
    cursor = con.execute(
        """
        select BTI_REFERENCE, NOMENCLATURE_CODE, lower(LANGUAGE), KEYWORDS, DESCRIPTION_OF_GOODS,
               CLASSIFICATION_JUSTIFICATION, START_DATE_OF_VALIDITY, END_DATE_OF_VALIDITY
        from bti
        where STATUS = 'VALID' or END_DATE_OF_VALIDITY >= ?
        order by BTI_REFERENCE, START_DATE_OF_VALIDITY desc
        """,
        [cutoff],
    )
    seen: set[str] = set()
    while rows := cursor.fetchmany(5000):
        for reference, code, language, keywords, goods, justification, start, end in rows:
            codes = codes_of([str(code or "")])
            if not reference or reference in seen or not codes or not goods:
                continue
            seen.add(reference)
            text = "\n\n".join(t.strip() for t in (goods, justification or "") if t and t.strip())
            yield Passage(
                source="bti", reference=f"BTI {reference}", codes=codes, language=language or "",
                title=(keywords or goods.splitlines()[0])[:TITLE], text=text,
                valid_from=start, valid_to=end,
            )  # fmt: skip


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--old-repo", type=Path, default=ROOT.parent / "customs_automation")
    parser.add_argument("--source", choices=["notes", "cn", "bti", "all"], default="all")
    args = parser.parse_args()
    old: Path = args.old_repo
    store = PostgresKnowledge(get_sessionmaker())
    jobs: list[tuple[KnowledgeSource, Iterator[Passage]]] = []
    if args.source in ("notes", "all"):
        hierarchy = old / OLD_DATA / "hs_notes" / "customs_hierarchy.json"
        legal = [p for p in hierarchy_passages(hierarchy) if p.source == "legal_note"]
        wco = [p for p in hierarchy_passages(hierarchy) if p.source == "wco_note"]
        jobs += [("legal_note", iter(legal)), ("wco_note", iter(wco))]
    if args.source in ("cn", "all"):
        jobs.append(("cn_note", cn_passages(old / OLD_DATA / "cn_notes" / "cn_notes_parsed.json")))
    if args.source in ("bti", "all"):
        jobs.append(("bti", bti_passages(old / "data" / "bti.duckdb", datetime.now(UTC).date())))
    for source, passages in jobs:
        print(f"{source}: {await store.replace_source(source, passages)} passages")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
