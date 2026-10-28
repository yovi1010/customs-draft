"""The trace store (ARCHITECTURE.md §10.2): data, not logs, for the developer's debug view.

Saved when a packet is processed: every page's layout lines (text, polygon, OCR
confidence) and every LLM call with its raw answer, linked to the packet, the document
and the stage. Read back as one ``PacketTrace`` for ``/debug/packets/{id}``. Calls are
content-addressed (the same file in two packets makes the same call), so each packet
keeps its own rows and reprocessing a packet replaces them.
"""

from collections.abc import Mapping
from decimal import Decimal

from pydantic import BaseModel, ConfigDict
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from docuai.core.ids import new_id
from docuai.db.tables import Document, File, LlmCall, ObservationRow, Page
from docuai.facts.layout import LayoutLine
from docuai.facts.observations import Observation
from docuai.jobs.pipeline import PacketRun


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True)


class TracePoint(_Model):
    x: float
    y: float


class TraceLine(_Model):
    line_id: str
    text: str
    polygon: tuple[TracePoint, ...]
    confidence: Decimal | None


class TracePage(_Model):
    file_id: str
    file_sha256: str  # for the file endpoint
    filename: str
    number: int
    text_source: str
    lines: tuple[TraceLine, ...]


class TraceDocument(_Model):
    document_key: str
    doc_type: str
    file_id: str
    first_page: int
    last_page: int


class TraceObservation(_Model):
    observation_id: str
    document_id: str
    field_key: str
    row_id: str | None
    raw_value: str
    normalized_value: str | None
    confidence: Decimal
    page_number: int
    line_ids: tuple[str, ...]
    extractor_version: str
    derived_by: str | None  # the derivation's operation, for values code computed


class TraceCall(_Model):
    call_id: str
    stage: str | None
    document_key: str | None
    provider: str
    model: str
    latency_ms: int
    input_tokens: int
    output_tokens: int
    output: str


class PacketTrace(_Model):
    packet_id: str
    documents: tuple[TraceDocument, ...]
    pages: tuple[TracePage, ...]
    observations: tuple[TraceObservation, ...]
    calls: tuple[TraceCall, ...]


async def save_trace(
    db: AsyncSession,
    *,
    company_id: str,
    packet_id: str,
    run: PacketRun,
    file_ids: Mapping[str, str],
) -> None:
    for file in run.files:
        for page in file.pages:
            statement = insert(Page).values(
                id=new_id("pg"),
                company_id=company_id,
                file_id=file_ids[file.filename],
                page_key=page.page_id,
                number=page.number,
                width=page.width,
                height=page.height,
                rotation=page.rotation,
                text_source=page.text_source,
                lines=[_line(line) for line in page.lines],
            )
            await db.execute(
                statement.on_conflict_do_update(
                    index_elements=["company_id", "file_id", "number"],
                    set_={"lines": statement.excluded.lines},
                )
            )
    links: dict[str, tuple[str, str | None]] = {}
    for file in run.files:
        for call_id in file.segment_call_ids:
            links[call_id] = ("segment", None)
        for call_id in file.ocr_call_ids:
            links[call_id] = ("ocr", None)
    for call_id in run.hs_call_ids:
        links[call_id] = ("hs_suggest", None)
    for document in run.documents:
        if document.call_id:
            links[document.call_id] = ("extract", document.info.document_id)
        if document.second_look_call_id:
            links[document.second_look_call_id] = ("second_look", document.info.document_id)
    await db.execute(
        delete(LlmCall).where(LlmCall.company_id == company_id, LlmCall.packet_id == packet_id)
    )
    for trace in run.traces:
        stage, document_key = links.get(trace.call_id, (None, None))
        db.add(
            LlmCall(
                id=new_id("llm"),
                company_id=company_id,
                packet_id=packet_id,
                document_key=document_key,
                stage=stage,
                provider=trace.provider,
                model=trace.model,
                prompt_hash=trace.prompt_hash,
                schema_hash=trace.schema_hash,
                input_hash=trace.input_hash,
                request={"call_id": trace.call_id},
                response={
                    "output": trace.output,
                    "input_tokens": trace.usage.input_tokens,
                    "output_tokens": trace.usage.output_tokens,
                },
                latency_ms=trace.latency_ms,
            )
        )


def _line(line: LayoutLine) -> dict[str, object]:
    return {
        "line_id": line.line_id,
        "text": line.text,
        "polygon": [[x, y] for x, y in line.polygon],
        "confidence": None if line.confidence is None else str(line.confidence),
    }


async def load_trace(db: AsyncSession, company_id: str, packet_id: str) -> PacketTrace:
    files = {
        f.id: (f.filename, f.sha256)
        for f in await db.scalars(
            select(File).where(File.company_id == company_id, File.packet_id == packet_id)
        )
    }
    pages = await db.scalars(
        select(Page)
        .where(Page.company_id == company_id, Page.file_id.in_(files))
        .order_by(Page.file_id, Page.number)
    )
    documents = await db.scalars(
        select(Document)
        .where(Document.company_id == company_id, Document.packet_id == packet_id)
        .order_by(Document.document_key)
    )
    observations = await db.scalars(
        select(ObservationRow.payload).where(
            ObservationRow.company_id == company_id, ObservationRow.packet_id == packet_id
        )
    )
    calls = await db.scalars(
        select(LlmCall)
        .where(LlmCall.company_id == company_id, LlmCall.packet_id == packet_id)
        .order_by(LlmCall.stage, LlmCall.document_key)
    )
    return PacketTrace(
        packet_id=packet_id,
        documents=tuple(
            TraceDocument(
                document_key=d.document_key,
                doc_type=d.doc_type,
                file_id=d.file_id,
                first_page=d.first_page,
                last_page=d.last_page,
            )
            for d in documents
        ),
        pages=tuple(
            TracePage(
                file_id=p.file_id,
                filename=files[p.file_id][0],
                file_sha256=files[p.file_id][1],
                number=p.number,
                text_source=p.text_source,
                lines=tuple(_trace_line(raw) for raw in p.lines or ()),
            )
            for p in pages
        ),
        observations=tuple(_observation(Observation.model_validate(o)) for o in observations),
        calls=tuple(_call(c) for c in calls),
    )


def _trace_line(raw: dict[str, object]) -> TraceLine:
    polygon = raw.get("polygon")
    points = polygon if isinstance(polygon, list) else []
    confidence = raw.get("confidence")
    return TraceLine(
        line_id=str(raw.get("line_id", "")),
        text=str(raw.get("text", "")),
        polygon=tuple(TracePoint(x=float(p[0]), y=float(p[1])) for p in points),
        confidence=Decimal(confidence) if isinstance(confidence, str) else None,
    )


def _observation(o: Observation) -> TraceObservation:
    return TraceObservation(
        observation_id=o.observation_id, document_id=o.source.document_id,
        field_key=o.field_key, row_id=o.row_id, raw_value=o.raw_value,
        normalized_value=o.normalized_value, confidence=o.confidence,
        page_number=o.source.page_number, line_ids=o.source.line_ids,
        extractor_version=o.extractor_version,
        derived_by=o.derivation.operation if o.derivation else None,
    )  # fmt: skip


def _call(call: LlmCall) -> TraceCall:
    response = call.response
    output, tokens_in, tokens_out = (
        response.get("output"), response.get("input_tokens"), response.get("output_tokens"),
    )  # fmt: skip
    return TraceCall(
        call_id=str(call.request.get("call_id", call.id)),
        stage=call.stage,
        document_key=call.document_key,
        provider=call.provider,
        model=call.model,
        latency_ms=call.latency_ms,
        input_tokens=tokens_in if isinstance(tokens_in, int) else 0,
        output_tokens=tokens_out if isinstance(tokens_out, int) else 0,
        output=output if isinstance(output, str) else "",
    )
