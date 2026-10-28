"""Changing a document's type re-reads it with its new type's extractor (§5.2, `poe test-db`).

Segmentation typed the invoice "other", so it gave no goods lines. The user's
SetDocumentType queues an extract_document job; the worker reads the stored file again
(no new OCR or segmentation) and writes new observations next to the old ones.
"""

import json
from pathlib import Path

from pdf_fixtures import text_pdf
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from docuai.accounts.service import create_company_with_admin
from docuai.checks.catalogue import load_tolerances
from docuai.core.recording import FileRecorder, RecordingMode
from docuai.db.tables import ObservationRow
from docuai.draft.precedence import load_precedence
from docuai.draft.template import load_template
from docuai.hs.recorded import RecordedKnowledge
from docuai.ingest.ocr import OcrResult
from docuai.ingest.storage import LocalDiskStorage
from docuai.jobs.packets import CommandRequest, apply_command, create_from_upload, view_packet
from docuai.jobs.pipeline import LlmRole, PipelineDeps
from docuai.jobs.queue import claim
from docuai.jobs.worker import LEASE, run_job
from docuai.llm.client import LlmClient
from docuai.llm.interface import LlmCompletion, LlmRequest, Usage
from docuai.reference.conditions import ConditionsClient
from docuai.reference.rates import RatesClient
from docuai.reference.supplementary import SupplementaryClient
from docuai.reference.taric import TaricClient

LINES = ["COMMERCIAL INVOICE No 7", "Valve DN50 240 PCS 18.240,00 EUR", "Total 18.240,00 EUR"]
PDF = text_pdf(LINES * 4, step=20, size=10)


def cited(value: str, line: str) -> dict[str, str]:
    return {"value": value, "line": line}


class MistypedInvoice:
    """Segmentation calls the invoice "other"; the invoice extractor reads one goods row."""

    name = "scripted"
    supported_params = frozenset({"max_output_tokens", "temperature"})

    def __init__(self) -> None:
        self.extractions = 0

    async def complete(self, request: LlmRequest) -> LlmCompletion:
        if request.schema_name == "SegmentationAnswer":
            other = {
                "page": 1, "doc_type": "other", "certainty": "high", "heading": True,
                "page_number": None, "page_total": None, "references": [], "issuer": None,
                "continued": False,
            }  # fmt: skip
            answer: object = {"pages": [other]}
        else:
            self.extractions += 1
            header = dict.fromkeys(
                ["invoice_number", "invoice_date", "incoterm", "incoterm_place", "gross_mass",
                 "net_mass", "packages_count", "packages_kind", "country_of_origin",
                 "seller_name", "buyer_name", "origin_statement"]
            ) | {"currency": cited("EUR", "p1L3"),
                 "total_amount": cited("18.240,00", "p1L3") | {"currency": "EUR"}}  # fmt: skip
            row = dict.fromkeys(
                ["article_no", "quantity", "net_mass", "gross_mass", "commodity_code", "origin",
                 "packages_count"]
            ) | {"lines": ["p1L2"], "description": cited("Valve DN50", "p1L2"),
                 "amount": cited("18.240,00", "p1L2") | {"currency": None}}  # fmt: skip
            answer = {"decimal_separator": ",", "header": header, "rows": [row], "adjustments": []}
        return LlmCompletion(text=json.dumps(answer), usage=Usage())


class NoOcr:
    name = "none"

    async def read(
        self, data: bytes, media_type: str, *, sha256: str, pages: tuple[int, ...]
    ) -> OcrResult:  # type: ignore[override]
        raise AssertionError("native PDF must not need OCR")


def deps(tmp_path: Path, provider: MistypedInvoice) -> PipelineDeps:
    recorder = FileRecorder(tmp_path / "rec")
    llm = LlmClient(provider, recorder, RecordingMode.LIVE)
    replay = RecordingMode.REPLAY
    return PipelineDeps(
        storage=LocalDiskStorage(tmp_path / "files"), ocr=NoOcr(),
        reader=LlmRole(client=llm, model="r"),
        segment=LlmRole(client=llm, model="s"), extract=LlmRole(client=llm, model="e"),
        services=LlmRole(client=llm, model="v"),
        hs=LlmRole(client=llm, model="h"), knowledge=RecordedKnowledge(None, recorder, replay),
        precedence=load_precedence(), tolerances=load_tolerances(), template=load_template(),
        taric=TaricClient(recorder=recorder, mode=replay),
        rates=RatesClient(recorder=recorder, mode=replay),
        supplementary=SupplementaryClient(recorder=recorder, mode=replay),
        conditions=ConditionsClient(recorder=recorder, mode=replay),
    )  # fmt: skip


async def test_retyping_an_other_document_as_invoice_reads_its_goods_lines(
    db: AsyncSession, tmp_path: Path
) -> None:
    admin = await create_company_with_admin(db, company_name="A", username="b", password="x" * 12)
    company_id = admin.company_id
    provider = MistypedInvoice()
    pipeline = deps(tmp_path, provider)
    packet_id = await create_from_upload(
        db, pipeline.storage, company_id=company_id, user_id=admin.user_id,
        files=[("invoice.pdf", PDF)],
    )  # fmt: skip
    job = await claim(db, lease=LEASE)
    assert job is not None
    assert job.stage == "process_packet"
    await run_job(db, pipeline, job)

    view = await view_packet(db, company_id=company_id, packet_id=packet_id)
    [document] = view.state.documents
    assert document.doc_type == "other"
    assert view.state.draft.lines == ()
    assert provider.extractions == 0

    retyped = await apply_command(
        db, company_id=company_id, user_id=admin.user_id, packet_id=packet_id,
        request=CommandRequest(
            kind="SetDocumentType", target=f"documents[{document.document_id}].type",
            doc_type="commercial_invoice", before="other",
        ),
    )  # fmt: skip
    assert retyped.reading_documents == (document.document_id,)  # the workspace shows "reading"
    assert retyped.state.draft.lines == ()

    job = await claim(db, lease=LEASE)
    assert job is not None
    assert job.stage == "extract_document"
    assert (job.document_id, job.doc_type) == (document.document_id, "commercial_invoice")
    await run_job(db, pipeline, job)

    view = await view_packet(db, company_id=company_id, packet_id=packet_id)
    assert view.reading_documents == ()
    assert view.state.documents[0].doc_type == "commercial_invoice"
    [line] = view.state.draft.lines
    assert line.fields["description"].value == "Valve DN50"
    assert provider.extractions == 1
    count = await db.scalar(select(func.count()).select_from(ObservationRow))
    assert count is not None
    assert count > 0
    assert await claim(db, lease=LEASE) is None


async def test_a_type_without_an_extractor_queues_nothing(db: AsyncSession, tmp_path: Path) -> None:
    admin = await create_company_with_admin(db, company_name="A", username="b", password="x" * 12)
    pipeline = deps(tmp_path, MistypedInvoice())
    packet_id = await create_from_upload(
        db, pipeline.storage, company_id=admin.company_id, user_id=admin.user_id,
        files=[("invoice.pdf", PDF)],
    )  # fmt: skip
    job = await claim(db, lease=LEASE)
    assert job is not None
    await run_job(db, pipeline, job)
    view = await view_packet(db, company_id=admin.company_id, packet_id=packet_id)
    retyped = await apply_command(
        db, company_id=admin.company_id, user_id=admin.user_id, packet_id=packet_id,
        request=CommandRequest(
            kind="SetDocumentType", target=f"documents[{view.state.documents[0].document_id}].type",
            doc_type="quality_certificate", before="other",
        ),
    )  # fmt: skip
    assert retyped.reading_documents == ()
    assert await claim(db, lease=LEASE) is None
