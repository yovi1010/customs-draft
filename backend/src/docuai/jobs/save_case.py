"""Save as test case (ARCHITECTURE.md §10.2): a corrected packet becomes a draft corpus packet.

Writes ``<corpus_root>/<name>/`` in the layout of docs/test-packets.md: ``files/`` (the
original files, renamed by role; git-ignored), ``expected.json`` from the draft as
projected after the user's commands (status ``draft``, never ground truth) and
``notes.md``. Nothing is anonymised: that stays a manual step before anything is shared.
Party fields are left out of ``expected.json`` and listed under ``ignore``, as in the
other real packets.
"""

import asyncio
import json
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from docuai.db.tables import Document, File
from docuai.draft.attribution import Attribution
from docuai.draft.field_keys import HEADER_FIELDS, LINE_FIELDS, FieldSpec, ValueKind
from docuai.draft.model import DraftField, DraftState
from docuai.ingest.storage import Storage
from docuai.jobs.attribution import packet_attribution
from docuai.jobs.packets import PacketView, view_packet

NAME_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"  # the corpus packet id (expected.schema.json)
PARTY_FIELDS = ("exporter_name", "importer_name", "importer_eori", "declarant_eori")
_DESCRIPTION_MATCH = 40  # characters of the description used to match a line


class CorpusPacketExistsError(FileExistsError):
    pass


class SaveCaseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(pattern=NAME_PATTERN, max_length=80)


class SavedCase(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    path: str
    files: tuple[str, ...]
    corrections: int


class _CaseFile(BaseModel):
    model_config = ConfigDict(frozen=True)

    original: str
    name: str
    storage_key: str


async def save_test_case(
    db: AsyncSession, storage: Storage, *, company_id: str, packet_id: str, name: str,
    corpus_root: Path,
) -> SavedCase:  # fmt: skip
    folder = corpus_root / name
    if folder.exists():
        raise CorpusPacketExistsError(name)
    view = await view_packet(db, company_id=company_id, packet_id=packet_id)
    report = await packet_attribution(db, company_id=company_id, packet_id=packet_id)
    files = await _files(db, company_id, packet_id)
    documents = await _documents(db, company_id, packet_id, files, view.state)
    expected = expected_json(name, view, documents)
    notes = notes_md(name, view, files, report.attributions)
    contents = {f.name: await storage.get(f.storage_key) for f in files.values()}
    await asyncio.to_thread(_write, folder, expected, notes, contents)
    return SavedCase(
        name=name, path=str(folder), files=tuple(contents), corrections=len(report.attributions)
    )


async def _files(db: AsyncSession, company_id: str, packet_id: str) -> dict[str, _CaseFile]:
    rows = await db.scalars(
        select(File)
        .where(File.company_id == company_id, File.packet_id == packet_id)
        .order_by(File.created_at, File.filename)
    )
    found: dict[str, _CaseFile] = {}
    for number, row in enumerate(rows, start=1):
        suffix = Path(row.filename).suffix.lower() or ".pdf"
        found[row.id] = _CaseFile(
            original=row.filename, name=f"{number:02d}{suffix}", storage_key=row.storage_key
        )
    return found


async def _documents(
    db: AsyncSession, company_id: str, packet_id: str, files: dict[str, _CaseFile],
    state: DraftState,
) -> list[dict[str, str]]:  # fmt: skip
    """The expected document list: types after the user's commands, excluded ones noted."""
    active = {d.document_id: d for d in state.documents}
    rows = sorted(
        await db.scalars(
            select(Document).where(
                Document.company_id == company_id, Document.packet_id == packet_id
            )
        ),
        key=lambda d: (files[d.file_id].name, d.first_page),
    )
    found: list[dict[str, str]] = []
    for row in rows:
        document = active.get(row.document_key)
        pages = f"{row.first_page}" + (
            f"-{row.last_page}" if row.last_page != row.first_page else ""
        )
        entry = {
            "file": files[row.file_id].name,
            "pages": pages,
            "type": document.doc_type if document else row.doc_type,
        }
        if document is not None and not document.usable:
            entry["note"] = "not used for the draft (excluded, superseded, upstream or duplicate)"
        found.append(entry)
    return found


def expected_json(name: str, view: PacketView, documents: list[dict[str, str]]) -> str:
    draft = view.state.draft
    header = {
        spec.name: value
        for spec in HEADER_FIELDS
        if spec.name not in PARTY_FIELDS
        and (value := _value(spec, draft.header.get(spec.name))) is not None
    }
    lines = []
    for number, line in enumerate(draft.lines, start=1):
        description = _value(LINE_FIELDS[0], line.fields.get("description"))
        match: dict[str, str | int] = (
            {"description_contains": description[:_DESCRIPTION_MATCH].strip()}
            if description
            else {"row": number}
        )
        fields = {
            spec.name: value
            for spec in LINE_FIELDS
            if (value := _value(spec, line.fields.get(spec.name))) is not None
        }
        lines.append({"match": match, **fields})
    expected = {
        "packet": name,
        "status": "draft",
        "split": "development",
        "declaration_date": view.packet.created_at.date().isoformat(),
        "documents": documents,
        "header": header,
        "lines": lines,
        "findings": {"must": [], "must_not": []},
        "ignore": [f"header.{party}" for party in PARTY_FIELDS],
    }
    return json.dumps(expected, ensure_ascii=False, indent=2) + "\n"


def _value(spec: FieldSpec, field: DraftField | None) -> str | None:
    """The field's value as the corpus writes it, or None when the schema can't hold it."""
    if field is None or field.value is None:
        return None
    value = field.value
    if isinstance(value, Decimal):
        if spec.kind is ValueKind.COUNT:
            return format(value.to_integral_value(), "f") if value == int(value) else None
        return format(value, "f")
    if spec.name == "commodity_code":
        return value if value.isdigit() and len(value) in (4, 6, 8, 10) else None
    if spec.kind in (ValueKind.TEXT, ValueKind.PLACE):
        return value.strip() or None
    code = "".join(value.split()).upper()
    return code if code.isalnum() and code.isascii() else None


def notes_md(
    name: str, view: PacketView, files: dict[str, _CaseFile], corrections: tuple[Attribution, ...]
) -> str:
    packet = view.packet
    rows = "\n".join(f"| {f.original} | files/{f.name} |" for f in files.values())
    fixes = "\n".join(
        f"| `{a.target}` | {a.machine_value or '—'} | {a.corrected_value} | {a.category.value} |"
        for a in corrections
    )
    return f"""# {name}

Saved from packet `{packet.packet_id}` ("{packet.name}", created {packet.created_at.date()})
with **Save as test case** (ARCHITECTURE.md §10.2).

**Anonymised: no.** Before this packet is committed or shared, replace company names,
addresses, EORI/VAT numbers, person names and bank details in `files/` and here
(docs/test-packets.md, "Anonymising"), with the company's consent.

**Status: draft.** `expected.json` is the draft as projected after the user's commands,
not checked by a broker. Party fields are ignored until anonymised; `findings` is empty
and must be filled in by hand. `declaration_date` is the packet's upload date.
`recordings/` is not written: the packet needs a recorded run before it can be scored.

## What this packet tests

To be written: the reason it was saved, and what the pipeline got wrong.

## Corrections at save time

| Target | Draft value | Corrected | Attribution |
|---|---|---|---|
{fixes or "| — | — | — | — |"}

## Files

| Original filename | New filename |
|---|---|
{rows}
"""


def _write(folder: Path, expected: str, notes: str, contents: dict[str, bytes]) -> None:
    (folder / "files").mkdir(parents=True)
    for filename, data in contents.items():
        (folder / "files" / filename).write_bytes(data)
    (folder / "expected.json").write_text(expected, encoding="utf-8", newline="\n")
    (folder / "notes.md").write_text(notes, encoding="utf-8", newline="\n")
