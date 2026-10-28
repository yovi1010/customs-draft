"""Upload -> worker -> draft -> command, through the API against Postgres (`poe test-db`)."""

import hashlib
import json
from collections.abc import AsyncIterator
from decimal import Decimal
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from pdf_fixtures import text_pdf
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from docuai.accounts.service import create_company_with_admin
from docuai.api import packets as packet_routes
from docuai.api.app import create_app
from docuai.checks.catalogue import load_tolerances
from docuai.core.recording import FileRecorder, RecordingMode
from docuai.core.settings import get_settings
from docuai.db.engine import db_session, get_engine, get_sessionmaker
from docuai.draft.precedence import load_precedence
from docuai.draft.template import load_template
from docuai.hs.recorded import RecordedKnowledge
from docuai.ingest.ocr import OcrResult
from docuai.ingest.storage import LocalDiskStorage
from docuai.jobs.pipeline import LlmRole, PipelineDeps
from docuai.jobs.process import process_packet
from docuai.llm.client import LlmClient
from docuai.llm.interface import LlmCompletion, LlmRequest, Usage
from docuai.reference.conditions import ConditionsClient
from docuai.reference.rates import RatesClient
from docuai.reference.supplementary import SupplementaryClient
from docuai.reference.taric import TaricClient

PASSWORD = "correct horse battery"
LINES = ["COMMERCIAL INVOICE No 7", "Valve DN50 240 PCS 18.240,00 EUR", "Total 18.240,00 EUR"]


def make_invoice_pdf() -> bytes:
    return text_pdf(LINES * 4, step=20, size=10)  # enough words for a text layer


# Built once: the PDF writer stamps a creation time into every file it writes.
INVOICE_PDF = make_invoice_pdf()


def cited(value: str, line: str) -> dict[str, str]:
    return {"value": value, "line": line}


class Scripted:
    name = "scripted"
    supported_params = frozenset({"max_output_tokens", "temperature"})

    async def complete(self, request: LlmRequest) -> LlmCompletion:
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


@pytest.fixture
async def client(engine: AsyncEngine, tmp_path: Path) -> AsyncIterator[AsyncClient]:
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def session() -> AsyncIterator[AsyncSession]:
        async with sessions() as db:
            yield db

    app = create_app()
    app.dependency_overrides[db_session] = session
    app.dependency_overrides[packet_routes.storage] = lambda: LocalDiskStorage(tmp_path / "files")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="https://test") as http:
        yield http


async def test_upload_process_view_and_edit(
    client: AsyncClient, db: AsyncSession, tmp_path: Path
) -> None:
    admin = await create_company_with_admin(
        db, company_name="A", username="broker", password=PASSWORD
    )
    login = await client.post("/api/auth/login", json={"username": "broker", "password": PASSWORD})
    assert login.status_code == 200

    created = await client.post(
        "/api/packets", files=[("files", ("invoice.pdf", INVOICE_PDF, "application/pdf"))]
    )
    assert created.status_code == 201
    packet_id = created.json()["packet_id"]
    assert [p["packet_id"] for p in (await client.get("/api/packets")).json()] == [packet_id]

    llm = LlmClient(Scripted(), FileRecorder(tmp_path / "rec"), RecordingMode.LIVE)
    deps = PipelineDeps(
        storage=LocalDiskStorage(tmp_path / "files"),
        ocr=NoOcr(),
        reader=LlmRole(client=llm, model="r"),
        segment=LlmRole(client=llm, model="s"),
        extract=LlmRole(client=llm, model="e"),
        services=LlmRole(client=llm, model="v"),
        hs=LlmRole(client=llm, model="h"),
        knowledge=RecordedKnowledge(None, FileRecorder(tmp_path / "rec"), RecordingMode.REPLAY),
        precedence=load_precedence(), tolerances=load_tolerances(), template=load_template(),
        taric=TaricClient(recorder=FileRecorder(tmp_path / "rec"), mode=RecordingMode.REPLAY),
        rates=RatesClient(recorder=FileRecorder(tmp_path / "rec"), mode=RecordingMode.REPLAY),
        supplementary=SupplementaryClient(
            recorder=FileRecorder(tmp_path / "rec"), mode=RecordingMode.REPLAY
        ),
        conditions=ConditionsClient(
            recorder=FileRecorder(tmp_path / "rec"), mode=RecordingMode.REPLAY
        ),
    )  # fmt: skip
    # The invoice prints no commodity code, so its line needs one (HS-00, a decision).
    status = await process_packet(db, deps, company_id=admin.company_id, packet_id=packet_id)
    assert status == "needs_attention"

    view = (await client.get(f"/api/packets/{packet_id}")).json()
    decisions = {
        f["rule_id"]
        for f in view["state"]["findings"]
        if f["severity"] in ("blocker", "decision") and not f["accepted"]
    }
    assert decisions == {"HS-00"}
    candidate = view["state"]["draft"]["header"]["invoice_total"]["decision"]["candidates"][0]
    evidence = candidate["evidence"]
    assert (evidence["page_number"], evidence["printed"]) == (1, "18.240,00")
    original = await client.get(f"/api/packets/{packet_id}/files/{evidence['file_sha256']}")
    assert original.status_code == 200
    assert original.headers["content-type"] == "application/pdf"
    assert original.content == INVOICE_PDF
    assert (await client.get(f"/api/packets/{packet_id}/files/{'0' * 64}")).status_code == 404
    header = view["state"]["draft"]["header"]
    assert Decimal(header["invoice_total"]["value"]) == Decimal("18240.00")
    assert view["packet"]["status"] == "needs_attention"
    assert [(f["filename"], f["status"]) for f in view["files"]] == [("invoice.pdf", "read")]

    trace = (await client.get(f"/api/debug/packets/{packet_id}")).json()  # the admin's view
    assert [p["number"] for p in trace["pages"]] == [1]
    assert any("18.240,00" in line["text"] for line in trace["pages"][0]["lines"])
    assert {c["stage"] for c in trace["calls"]} == {"segment", "extract"}
    extract = next(c for c in trace["calls"] if c["stage"] == "extract")
    assert '"18.240,00"' in extract["output"]  # the raw answer, as the model gave it
    assert any(o["field_key"] == "header.invoice_total" for o in trace["observations"])
    assert (await client.get("/api/debug/packets/pkt-missing")).status_code == 404

    settings = {"sender": "Broker", "sender_code": "BG999999999", "recipient": "BG Customs",
                "recipient_code": "BGCUST", "lodging_office": "BG005800",
                "declarant_eori": "BG999999999"}  # fmt: skip
    saved = await client.put("/api/company/settings", json=settings)
    assert saved.status_code == 200
    assert (await client.get("/api/company/settings")).json() == settings
    readiness = (
        await client.get(f"/api/packets/{packet_id}/export?lrn=26091700000001H000001")
    ).json()
    assert readiness["xml_complete"] is False  # no commodity code, mass or package kind yet
    gap_targets = {gap["target"].rpartition(".")[2] for gap in readiness["gaps"]}
    assert {"commodity_code", "gross_mass_kg", "packages_kind"} <= gap_targets
    assert "lodging_office" not in gap_targets  # the company settings filled it
    assert readiness["lrn"] == "26091700000001H000001"
    proposed = (await client.get(f"/api/packets/{packet_id}/export")).json()["lrn"]
    assert len(proposed) <= 22
    assert "DAI" in proposed  # no LRN typed: the packet's date, "DAI" and its id
    assert "lrn" not in {gap["target"].rpartition(".")[2] for gap in readiness["gaps"]}
    pdf = await client.get(f"/api/packets/{packet_id}/export/pdf?locale=en")
    assert (pdf.status_code, pdf.headers["content-type"]) == (200, "application/pdf")
    xlsx = await client.get(f"/api/packets/{packet_id}/export/xlsx?locale=bg")
    assert xlsx.status_code == 200
    assert xlsx.content[:2] == b"PK"
    xml = await client.get(f"/api/packets/{packet_id}/export/xml")  # incomplete, never blocked
    assert (xml.status_code, xml.headers["content-type"]) == (200, "application/xml")
    assert b"INCOMPLETE" in xml.content
    preview = await client.get(f"/api/packets/{packet_id}/export/preview?lrn=26091700000001H000001")
    assert preview.status_code == 200
    sections = preview.json()["sections"]
    assert [s["kind"] for s in sections[:4]] == ["message", "header", "parties", "shipment"]
    lrn_row = next(r for r in sections[1]["rows"] if r["label"] == "lrn")
    assert (lrn_row["value"], lrn_row["source"]) == ("26091700000001H000001", "lrn")
    missing = (await client.get("/api/packets/pkt-missing/export/preview")).status_code
    assert missing == 404

    edited = await client.post(
        f"/api/packets/{packet_id}/commands",
        json={"kind": "SetValue", "target": "header.incoterm", "value": "FCA", "before": None},
    )
    assert edited.status_code == 200
    incoterm = edited.json()["state"]["draft"]["header"]["incoterm"]
    assert (incoterm["value"], incoterm["status"]) == ("FCA", "edited")

    bad = await client.post(
        f"/api/packets/{packet_id}/commands",
        json={"kind": "SetValue", "target": "header.nope", "value": "x"},
    )
    assert bad.status_code == 422


async def test_packets_are_invisible_to_other_companies(
    client: AsyncClient, db: AsyncSession
) -> None:
    await create_company_with_admin(db, company_name="A", username="a", password=PASSWORD)
    await create_company_with_admin(db, company_name="B", username="b", password=PASSWORD)
    await client.post("/api/auth/login", json={"username": "a", "password": PASSWORD})
    created = await client.post(
        "/api/packets", files=[("files", ("x.pdf", INVOICE_PDF, "application/pdf"))]
    )
    packet_id = created.json()["packet_id"]
    await client.post("/api/auth/logout")
    await client.post("/api/auth/login", json={"username": "b", "password": PASSWORD})
    assert (await client.get(f"/api/packets/{packet_id}")).status_code == 404
    sha = hashlib.sha256(INVOICE_PDF).hexdigest()
    assert (await client.get(f"/api/packets/{packet_id}/files/{sha}")).status_code == 404
    assert (await client.get("/api/packets")).json() == []


async def test_packet_routes_need_a_session(client: AsyncClient) -> None:
    assert (await client.get("/api/packets")).status_code == 401


def deps(tmp_path: Path) -> PipelineDeps:
    recorder = FileRecorder(tmp_path / "rec")
    llm = LlmClient(Scripted(), recorder, RecordingMode.LIVE)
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


async def test_a_correction_is_attributed_and_saved_as_a_test_case(
    client: AsyncClient, db: AsyncSession, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    corpus = tmp_path / "corpus"
    monkeypatch.setenv("DOCUAI_CORPUS_ROOT", str(corpus))
    for cached in (get_settings, get_engine, get_sessionmaker):  # bound to an earlier test's loop
        cached.cache_clear()
    admin = await create_company_with_admin(
        db, company_name="A", username="admin", password=PASSWORD
    )
    await client.post("/api/auth/login", json={"username": "admin", "password": PASSWORD})
    created = await client.post(
        "/api/packets", files=[("files", ("invoice.pdf", INVOICE_PDF, "application/pdf"))]
    )
    packet_id = created.json()["packet_id"]
    await process_packet(db, deps(tmp_path), company_id=admin.company_id, packet_id=packet_id)
    await client.post(
        f"/api/packets/{packet_id}/commands",
        json={"kind": "SetValue", "target": "header.invoice_total", "value": "18340",
              "before": "18240.00"},
    )  # fmt: skip

    report = (await client.get(f"/api/debug/packets/{packet_id}/attribution")).json()
    (found,) = report["attributions"]
    assert (found["target"], found["category"]) == ("header.invoice_total", "missing_data")
    assert found["extractor_version"]  # the counts are per extractor version
    company = (await client.get("/api/debug/attribution")).json()
    assert (company["packets"], company["corrections"]) == (1, 1)
    assert [c["packet"]["packet_id"] for c in company["corrected"]] == [packet_id]
    assert company["counts"] == report["counts"]

    url = f"/api/debug/packets/{packet_id}/test-case"
    saved = await client.post(url, json={"name": "invoice-total-typed"})
    assert saved.status_code == 201
    folder = corpus / "invoice-total-typed"
    assert (folder / "files" / "01.pdf").read_bytes() == INVOICE_PDF
    expected = json.loads((folder / "expected.json").read_text(encoding="utf-8"))
    assert expected["header"]["invoice_total"] == "18340"  # the user's value
    assert expected["documents"] == [{"file": "01.pdf", "pages": "1", "type": "commercial_invoice"}]
    assert "Anonymised: no" in (folder / "notes.md").read_text(encoding="utf-8")
    assert (await client.post(url, json={"name": "invoice-total-typed"})).status_code == 409
    assert (await client.post(url, json={"name": "Not A Slug"})).status_code == 422
    await get_engine().dispose()
    for cached in (get_settings, get_engine, get_sessionmaker):
        cached.cache_clear()
