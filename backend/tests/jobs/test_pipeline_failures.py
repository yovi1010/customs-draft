"""A failure in one file or one document never fails the packet (ARCHITECTURE.md §8).

Whatever the exception, the packet still gets a draft: a file whose splitting failed is a
FileFailure (DOC-04, or BLK-03 when nothing else was read), a document whose extraction
failed keeps its error (DOC-05), and the other documents are read as usual.
"""

import json
from pathlib import Path

from pdf_fixtures import text_pdf

from docuai.checks.catalogue import load_tolerances
from docuai.core.recording import FileRecorder, RecordingMode
from docuai.core.retry import ProviderError
from docuai.draft.precedence import load_precedence
from docuai.draft.template import load_template
from docuai.hs.recorded import RecordedKnowledge
from docuai.ingest.ocr import OcrResult
from docuai.ingest.storage import LocalDiskStorage
from docuai.jobs.pipeline import LlmRole, PipelineDeps, run_packet
from docuai.llm.client import LlmClient
from docuai.llm.interface import LlmCompletion, LlmRequest, TextPart, Usage
from docuai.reference.conditions import ConditionsClient
from docuai.reference.rates import RatesClient
from docuai.reference.supplementary import SupplementaryClient
from docuai.reference.taric import TaricClient

LINES = ["COMMERCIAL INVOICE No 7", "Valve DN50 240 PCS 18.240,00 EUR", "Total 18.240,00 EUR"]
INVOICE_PDF = text_pdf(LINES * 4, step=20, size=10)
OTHER_PDF = text_pdf(["PACKING LIST No 7", "Valve DN50 2 pallets 980,5 kg"] * 6, step=20, size=10)


def cited(value: str, line: str) -> dict[str, str]:
    return {"value": value, "line": line}


class Scripted:
    """Segments every file as one invoice and reads it; raises where told to."""

    name = "scripted"
    supported_params = frozenset({"max_output_tokens", "temperature"})

    def __init__(self, raise_on: dict[str, Exception] | None = None, *, only_for: str = "") -> None:
        self.raise_on = raise_on or {}  # schema name -> the exception to raise, once
        self.only_for = only_for  # raise only on a request whose text contains this

    async def complete(self, request: LlmRequest) -> LlmCompletion:
        text = " ".join(part.text for part in request.user if isinstance(part, TextPart))
        if request.schema_name in self.raise_on and self.only_for in text:
            raise self.raise_on.pop(request.schema_name)
        if request.schema_name == "SegmentationAnswer":
            invoice = {
                "page": 1, "doc_type": "commercial_invoice", "certainty": "high", "heading": True,
                "page_number": None, "page_total": None, "references": [], "issuer": None,
                "continued": False,
            }  # fmt: skip
            answer: object = {"pages": [invoice]}
        else:
            header = dict.fromkeys(
                ["invoice_number", "invoice_date", "incoterm", "incoterm_place", "gross_mass",
                 "net_mass", "packages_count", "packages_kind", "country_of_origin",
                 "seller_name", "buyer_name", "origin_statement"]
            )  # fmt: skip
            header |= {
                "currency": cited("EUR", "p1L3"),
                "total_amount": cited("18.240,00", "p1L3") | {"currency": "EUR"},
            }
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


def deps(tmp_path: Path, provider: Scripted) -> PipelineDeps:
    recorder = FileRecorder(tmp_path / "rec")
    llm = LlmClient(provider, recorder, RecordingMode.LIVE)
    replay = RecordingMode.REPLAY
    return PipelineDeps(
        storage=LocalDiskStorage(tmp_path / "files"),
        ocr=NoOcr(),
        reader=LlmRole(client=llm, model="r"),
        segment=LlmRole(client=llm, model="s"),
        extract=LlmRole(client=llm, model="e"),
        services=LlmRole(client=llm, model="v"),
        hs=LlmRole(client=llm, model="h"),
        knowledge=RecordedKnowledge(None, recorder, replay),
        precedence=load_precedence(),
        tolerances=load_tolerances(),
        template=load_template(),
        taric=TaricClient(recorder=recorder, mode=replay),
        rates=RatesClient(recorder=recorder, mode=replay),
        supplementary=SupplementaryClient(recorder=recorder, mode=replay),
        conditions=ConditionsClient(recorder=recorder, mode=replay),
    )


async def test_an_unexpected_error_in_one_file_fails_that_file_only(tmp_path: Path) -> None:
    # a.pdf's split fails; files run concurrently, so pick it by its text, not by call order
    provider = Scripted({"SegmentationAnswer": KeyError("p9L1")}, only_for="PACKING LIST")
    run = await run_packet([("a.pdf", OTHER_PDF), ("b.pdf", INVOICE_PDF)], deps(tmp_path, provider))
    assert [(f.name, f.reason) for f in run.failed_files] == [("a.pdf", "KeyError: 'p9L1'")]
    assert not run.unreadable_files
    assert len(run.state.draft.lines) == 1  # b.pdf was read
    assert "DOC-04:packet" in {f.finding_id for f in run.state.findings}
    assert not [f for f in run.state.findings if f.rule_id.startswith("BLK")]


async def test_a_failed_only_file_is_the_blocker(tmp_path: Path) -> None:
    provider = Scripted({"SegmentationAnswer": ProviderError("provider returned 503")})
    run = await run_packet([("a.pdf", INVOICE_PDF)], deps(tmp_path, provider))
    assert run.failed_files[0].reason == "provider returned 503"
    blockers = [f for f in run.state.findings if f.rule_id == "BLK-03"]
    assert blockers
    assert "provider returned 503" in blockers[0].params["files"]
    assert "DOC-04:packet" not in {f.finding_id for f in run.state.findings}


async def test_an_unexpected_error_in_one_document_keeps_the_document_with_its_error(
    tmp_path: Path,
) -> None:
    provider = Scripted({"InvoiceExtraction": ValueError("not a customs number: '?'")})
    run = await run_packet([("a.pdf", INVOICE_PDF)], deps(tmp_path, provider))
    (document,) = run.documents
    assert document.info.error == "ValueError: not a customs number: '?'"
    assert not run.observations
    ids = {f.finding_id for f in run.state.findings}
    assert f"DOC-05:documents[{document.info.document_id}]" in ids
    assert run.state.documents[0].error == document.info.error
