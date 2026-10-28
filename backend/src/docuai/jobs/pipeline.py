"""The packet pipeline: ingest -> OCR -> segment -> extract -> second look -> reference + HS
-> project (§7, §8).

One path: the worker and the corpus runner both call ``run_packet``. Failures are isolated
per file and per document, whatever the exception: a file whose OCR or splitting failed is
a ``FileFailure`` (DOC-04), a document whose extraction failed carries its ``error``
(DOC-05), and the packet still gets a draft.
Providers sit behind record/replay, so a corpus run in replay mode is deterministic.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from docuai.checks.catalogue import Tolerances
from docuai.core.recording import RecordingMissingError
from docuai.core.retry import ProviderError
from docuai.draft.commands import Command
from docuai.draft.document_types import load_document_types
from docuai.draft.documents import DocumentInfo
from docuai.draft.model import DraftState, FileFailure
from docuai.draft.precedence import PrecedenceTable
from docuai.draft.template import DeclarationTemplate
from docuai.extract.builder import ExtractionResult
from docuai.extract.evidence import DocumentPages
from docuai.extract.invoice import extract_invoice
from docuai.extract.key_fields import extract_key_fields
from docuai.extract.packing_list import extract_packing_list
from docuai.extract.segment import segment_file
from docuai.extract.services import extract_services
from docuai.extract.transport import extract_transport
from docuai.facts.layout import IngestedFile, Page
from docuai.facts.observations import Observation
from docuai.hs.knowledge import KnowledgeSearch
from docuai.ingest.ocr import OcrProvider, apply_ocr
from docuai.ingest.pdf import UnreadableFileError
from docuai.ingest.service import ingest_file
from docuai.ingest.storage import Storage
from docuai.jobs.enrich import HsServices, ReferenceServices, enriched_state
from docuai.jobs.second_look import look_again
from docuai.llm.client import CallTrace, LlmClient
from docuai.llm.interface import StructuredOutputError
from docuai.projection.project import ProjectionInputs
from docuai.reference.conditions import ConditionsClient
from docuai.reference.rates import RatesClient
from docuai.reference.supplementary import SupplementaryClient
from docuai.reference.taric import TaricClient

type Extractor = Callable[[DocumentPages, LlmClient, str], Awaitable[ExtractionResult]]
# ``on_file_read(name, status, error)``: status "read", "unreadable" or "failed".
type OnFileRead = Callable[[str, str, str | None], Awaitable[None]]

logger = logging.getLogger(__name__)

# Registry extractor name -> implementation. A new extractor is a new entry (rule 6).
EXTRACTORS: dict[str, Extractor] = {
    "extract_invoice.v3": extract_invoice,
    "extract_packing_list.v1": extract_packing_list,
    "extract_key_fields.v2": extract_key_fields,
    "extract_transport.v2": extract_transport,
    "extract_services.v1": extract_services,
}
# Extractors that call the services role's model instead of the extract role's.
SERVICES_ROLE = frozenset({"extract_services.v1"})


@dataclass(frozen=True)
class LlmRole:
    """The client and model one pipeline role (segment, extract, hs) calls."""

    client: LlmClient
    model: str


@dataclass(frozen=True)
class PipelineDeps:
    """The providers and data a run needs (built from settings by jobs/providers.py)."""

    storage: Storage
    ocr: OcrProvider
    reader: LlmRole  # the page reader's model: OCR and the second look (§8.1)
    segment: LlmRole
    extract: LlmRole
    services: LlmRole  # service invoices (extract_services)
    hs: LlmRole
    knowledge: KnowledgeSearch  # customs knowledge for the HS suggester
    precedence: PrecedenceTable
    tolerances: Tolerances
    template: DeclarationTemplate
    taric: TaricClient
    rates: RatesClient
    supplementary: SupplementaryClient
    conditions: ConditionsClient


class DocumentRun(BaseModel):
    model_config = ConfigDict(frozen=True)

    info: DocumentInfo
    filename: str
    pages: tuple[int, int]
    type_confidence: Decimal
    extractor_version: str | None = None
    call_id: str | None = None  # the extraction call (trace, §10.2)
    second_look_call_id: str | None = None  # the second look at its read pages


class FilePages(BaseModel):
    """A file's pages with their layout lines, and its segmentation call (trace, §10.2)."""

    model_config = ConfigDict(frozen=True)

    filename: str
    pages: tuple[Page, ...]
    segment_call_id: str | None = None
    ocr_call_ids: tuple[str, ...] = ()  # the page reader's calls


class PacketRun(BaseModel):
    model_config = ConfigDict(frozen=True)

    documents: tuple[DocumentRun, ...]
    observations: tuple[Observation, ...]
    traces: tuple[CallTrace, ...]
    problems: tuple[str, ...]
    missing_recordings: int
    unreadable_files: tuple[str, ...]
    failed_files: tuple[FileFailure, ...] = ()  # readable, but OCR or splitting failed
    files: tuple[FilePages, ...] = ()
    hs_call_ids: tuple[str, ...] = ()  # the HS suggester's calls (trace, §10.2)
    state: DraftState


class _FileRun(BaseModel):
    model_config = ConfigDict(frozen=True)

    documents: tuple[DocumentRun, ...] = ()
    observations: tuple[Observation, ...] = ()
    traces: tuple[CallTrace, ...] = ()
    problems: tuple[str, ...] = ()
    missing_recordings: int = 0
    unreadable: bool = False
    failed: str | None = None  # why OCR or splitting failed (DOC-04)
    pages: FilePages | None = None

    @property
    def status(self) -> str:
        return "unreadable" if self.unreadable else "failed" if self.failed else "read"


async def run_packet(
    files: Sequence[tuple[str, bytes]],
    deps: PipelineDeps,
    commands: Sequence[Command] = (),
    reference_date: date | None = None,
    on_file_read: OnFileRead | None = None,
) -> PacketRun:
    """``on_file_read`` is called as each file is read (progress, §5.2)."""

    async def run_one(name: str, data: bytes) -> _FileRun:
        run = await _run_file(name, data, deps)
        if on_file_read is not None:
            await on_file_read(name, run.status, run.failed)
        return run

    runs = await asyncio.gather(*(run_one(name, data) for name, data in files))
    unreadable = tuple(name for (name, _), run in zip(files, runs, strict=True) if run.unreadable)
    failed = tuple(
        FileFailure(name=name, reason=run.failed)
        for (name, _), run in zip(files, runs, strict=True)
        if run.failed is not None
    )
    documents = tuple(d for run in runs for d in run.documents)
    observations = tuple(o for run in runs for o in run.observations)
    inputs = ProjectionInputs(
        documents=tuple(d.info for d in documents),
        observations=observations,
        commands=tuple(commands),
        precedence=deps.precedence,
        tolerances=deps.tolerances,
        template=deps.template,
        unreadable_files=unreadable,
        failed_files=failed,
    )
    on = reference_date or datetime.now(UTC).date()
    state, hs_traces = await enriched_state(
        inputs,
        ReferenceServices(
            taric=deps.taric,
            rates=deps.rates,
            supplementary=deps.supplementary,
            conditions=deps.conditions,
        ),
        HsServices(client=deps.hs.client, model=deps.hs.model, knowledge=deps.knowledge),
        on,
    )
    return PacketRun(
        documents=documents,
        observations=observations,
        traces=(*(t for run in runs for t in run.traces), *hs_traces),
        problems=tuple(p for run in runs for p in run.problems),
        missing_recordings=sum(run.missing_recordings for run in runs),
        unreadable_files=unreadable,
        failed_files=failed,
        files=tuple(run.pages for run in runs if run.pages is not None),
        hs_call_ids=tuple(t.call_id for t in hs_traces),
        state=state,
    )


class DocumentRead(BaseModel):
    """One document read by the extractor its type uses (none for an unextracted type)."""

    model_config = ConfigDict(frozen=True)

    document: DocumentRun
    observations: tuple[Observation, ...] = ()
    traces: tuple[CallTrace, ...] = ()
    problems: tuple[str, ...] = ()
    missing_recordings: int = 0


async def read_document(
    document: DocumentPages, name: str, deps: PipelineDeps, type_confidence: Decimal
) -> DocumentRead:
    """Extract one document; a failure is its ``error`` (DOC-05), never an exception (§8)."""
    extractor_name = load_document_types().extractor(document.doc_type)
    extractor = EXTRACTORS.get(extractor_name) if extractor_name else None
    result: ExtractionResult | None = None
    error: str | None = None
    problems: list[str] = []
    missing = 0
    if extractor is not None:
        try:
            role = deps.services if extractor_name in SERVICES_ROLE else deps.extract
            result = await extractor(document, role.client, role.model)
        except RecordingMissingError:
            missing += 1
            problems.append(f"{name} {document.document_id}: no recording")
        except (ProviderError, StructuredOutputError) as exc:
            error = str(exc)
        except Exception as exc:  # the document fails, the file's others go on (§8)
            logger.exception("reading %s %s failed", name, document.document_id)
            error = f"{type(exc).__name__}: {exc}"
    if error is not None:
        problems.append(f"{name} {document.document_id}: {error}")
    if result is not None:
        problems.extend(f"{name}: {p}" for p in result.problems)
    return DocumentRead(
        document=DocumentRun(
            info=DocumentInfo(
                document_id=document.document_id,
                doc_type=document.doc_type,
                decimal_separator=result.decimal_separator if result else None,
                error=error,
            ),
            filename=name,
            pages=(document.pages[0].number, document.pages[-1].number),
            type_confidence=type_confidence,
            extractor_version=result.extractor_version if result else None,
            call_id=result.trace.call_id if result else None,
        ),
        observations=result.observations if result else (),
        traces=(result.trace,) if result else (),
        problems=tuple(problems),
        missing_recordings=missing,
    )


async def read_pages(
    name: str, data: bytes, deps: PipelineDeps
) -> tuple[IngestedFile, tuple[CallTrace, ...]]:
    """A file's pages and layout lines, OCR included (the OCR calls replay from the cache)."""
    ingested = await ingest_file(data, name, deps.storage)
    return await apply_ocr(ingested, data, deps.ocr)


async def _run_file(name: str, data: bytes, deps: PipelineDeps) -> _FileRun:
    try:
        ingested, ocr_traces = await read_pages(name, data, deps)
        segmentation = await segment_file(ingested, deps.segment.client, deps.segment.model)
    except RecordingMissingError:
        return _FileRun(problems=(f"{name}: no recording",), missing_recordings=1)
    except UnreadableFileError as exc:
        return _FileRun(problems=(f"{name}: {exc}",), unreadable=True)
    except (ProviderError, StructuredOutputError) as exc:
        return _FileRun(problems=(f"{name}: {exc}",), failed=str(exc))
    except Exception as exc:  # anything else fails this file only, never the packet (§8)
        logger.exception("reading %s failed", name)
        reason = f"{type(exc).__name__}: {exc}"
        return _FileRun(problems=(f"{name}: {reason}",), failed=reason)

    documents: list[DocumentRun] = []
    observations: list[Observation] = []
    traces = [*ocr_traces, *([segmentation.trace] if segmentation.trace else [])]
    problems = [f"{name}: {p}" for p in segmentation.problems]
    missing = 0
    file = (name, data, ingested.file.media_type)
    for segment in segmentation.segments:
        read = await read_document(segment.document, name, deps, segment.type_confidence)
        look = await look_again(
            segment.document, read.observations, file, deps.reader.client, deps.reader.model
        )
        call_id = look.trace.call_id if look.trace else None
        documents.append(read.document.model_copy(update={"second_look_call_id": call_id}))
        observations.extend((*read.observations, *look.observations))
        traces.extend((*read.traces, *((look.trace,) if look.trace else ())))
        problems.extend((*read.problems, *look.problems))
        missing += read.missing_recordings + look.missing_recordings
    return _FileRun(
        documents=tuple(documents),
        observations=tuple(observations),
        traces=tuple(traces),
        problems=tuple(problems),
        missing_recordings=missing,
        pages=FilePages(
            filename=name,
            pages=ingested.pages,
            segment_call_id=segmentation.trace.call_id if segmentation.trace else None,
            ocr_call_ids=tuple(t.call_id for t in ocr_traces),
        ),
    )
