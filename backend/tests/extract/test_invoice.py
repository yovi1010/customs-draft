"""Invoice extraction in-process: PDF -> ingest -> extract (scripted model) -> project()."""

import json
from decimal import Decimal
from pathlib import Path

from pdf_fixtures import text_pdf

from docuai.checks.catalogue import load_tolerances
from docuai.core.recording import FileRecorder, RecordingMode
from docuai.draft.documents import DocumentInfo
from docuai.draft.model import DraftState, FieldStatus
from docuai.draft.precedence import load_precedence
from docuai.extract.evidence import DocumentPages
from docuai.extract.invoice import extract_invoice, extractor_version
from docuai.facts.observations import Observation
from docuai.ingest.service import ingest_file
from docuai.ingest.storage import LocalDiskStorage
from docuai.llm.client import LlmClient
from docuai.llm.interface import LlmCompletion, LlmRequest, TextPart, Usage
from docuai.projection.project import ProjectionInputs, project

LINES = [
    "COMMERCIAL INVOICE No 2024-118",  # p1L1
    "Delivery terms FCA Izmir",  # p1L2
    "Country of origin TR",  # p1L3
    "Ball valve DN50 240 PCS 18.240,00 EUR",  # p1L4
    "Gate valve DN80 120 PCS 30.080,00 EUR",  # p1L5
    "Total gross weight 1,226 t",  # p1L6
    "Total 48.320,00 EUR",  # p1L7
    "Quantity (t) Description Amount",  # p1L8: a column heading with the unit
    "The exporter of the products covered by this document declares",  # p1L9
]


def row(line: str, description: str, quantity: str, amount: str) -> dict[str, object]:
    return {
        "lines": [line], "description": {"value": description, "line": line},
        "article_no": None,
        "quantity": {"value": quantity, "unit": "PCS", "line": line, "unit_line": line},
        "amount": {"value": amount, "currency": "EUR", "line": line}, "net_mass": None,
        "gross_mass": None,
        "commodity_code": None, "origin": None, "packages_count": None,
    }  # fmt: skip


ANSWER = {
    "decimal_separator": ",",
    "header": {
        "invoice_number": {"value": "2024-118", "line": "p1L1"},
        "invoice_date": None,
        "currency": {"value": "EUR", "line": "p1L7"},
        "total_amount": {"value": "48.320,00", "currency": "EUR", "line": "p1L7"},
        "incoterm": {"value": "FCA", "line": "p1L2"},
        "incoterm_place": {"value": "Izmir", "line": "p1L3"},  # wrong line: unverified
        "gross_mass": {"value": "1,226", "unit": "t", "line": "p1L6", "unit_line": "p1L6"},
        "net_mass": None,
        "packages_count": {"value": "10", "line": "p9L1"},  # invented line: dropped
        "packages_kind": None,
        "country_of_origin": {"value": "TR", "line": "p1L3"},
        "seller_name": None,
        "buyer_name": None,
        "origin_statement": None,
    },
    "rows": [
        row("p1L4", "Ball valve DN50", "240", "18.240,00"),
        row("p1L5", "Gate valve DN80", "120", "30.080,00"),
    ],
    "adjustments": [],
}


class Scripted:
    name = "scripted"
    supported_params = frozenset({"max_output_tokens", "temperature"})

    def __init__(self, answer: dict[str, object] = ANSWER) -> None:
        self.answer = answer
        self.requests: list[LlmRequest] = []

    async def complete(self, request: LlmRequest) -> LlmCompletion:
        self.requests.append(request)
        return LlmCompletion(text=json.dumps(self.answer), usage=Usage())


def invoice_pdf() -> bytes:
    return text_pdf(LINES)


async def test_invoice_pdf_to_draft(tmp_path: Path) -> None:
    ingested = await ingest_file(invoice_pdf(), "invoice.pdf", LocalDiskStorage(tmp_path / "f"))
    document = DocumentPages(
        document_id=f"{ingested.file.sha256}:1-1",
        doc_type="commercial_invoice",
        file_id=ingested.file.file_id,
        file_sha256=ingested.file.sha256,
        pages=ingested.pages,
    )
    provider = Scripted()
    client = LlmClient(provider, FileRecorder(tmp_path / "rec"), RecordingMode.LIVE)
    result = await extract_invoice(document, client, model="test-model")

    part = provider.requests[0].user[0]
    assert isinstance(part, TextPart)
    assert part.text.startswith("BEGIN_DOCUMENT\n--- page 1 ---\n[p1L1] COMMERCIAL INVOICE")
    assert result.problems == ("header.packages_count: cited line p9L1 does not exist",)
    assert result.extractor_version == extractor_version("test-model")[0]
    keys = sorted(o.field_key for o in result.observations)
    assert keys.count("row.origin") == 2  # header origin applied to both rows, with lineage
    assert all(o.derivation is not None for o in result.observations if o.field_key == "row.origin")
    assert "row.gross_mass_kg" not in keys  # an invoice total is not split over two rows

    state = project(
        ProjectionInputs(
            documents=(
                DocumentInfo(
                    document_id=document.document_id,
                    doc_type="commercial_invoice",
                    decimal_separator=result.decimal_separator,
                ),
            ),
            observations=result.observations,
            commands=(),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )
    header = state.draft.header
    assert header["invoice_total"].value == Decimal("48320.00")
    assert header["invoice_currency"].value == "EUR"
    assert header["incoterm"].value == "FCA"
    assert header["gross_mass_kg"].value == Decimal(1226)  # 1,226 t converted by code
    assert header["incoterm_place"].status is FieldStatus.CHECK  # citation did not verify
    assert header["packages_count"].status is FieldStatus.MISSING
    first, second = state.draft.lines
    assert first.fields["description"].value == "Ball valve DN50"
    assert (first.fields["quantity"].value, first.fields["unit"].value) == (Decimal(240), "PCE")
    assert second.fields["amount"].value == Decimal("30080.00")
    assert first.fields["origin"].value == "TR"
    assert not [f for f in state.findings if f.rule_id == "VAL-01"]  # 18240 + 30080 = 48320


async def test_the_only_row_takes_the_invoice_totals(tmp_path: Path) -> None:
    ingested = await ingest_file(invoice_pdf(), "invoice.pdf", LocalDiskStorage(tmp_path / "f"))
    document = DocumentPages(
        document_id=f"{ingested.file.sha256}:1-1",
        doc_type="commercial_invoice",
        file_id=ingested.file.file_id,
        file_sha256=ingested.file.sha256,
        pages=ingested.pages,
    )
    one_row = ANSWER | {"rows": [row("p1L4", "Ball valve DN50", "240", "18.240,00")]}
    client = LlmClient(Scripted(one_row), FileRecorder(tmp_path / "rec"), RecordingMode.LIVE)
    result = await extract_invoice(document, client, model="test-model")
    gross = [o for o in result.observations if o.field_key == "row.gross_mass_kg"]
    assert [(o.raw_value, o.normalized_value) for o in gross] == [("1,226", "1226")]
    assert gross[0].derivation is not None
    assert gross[0].derivation.operation == "total_of_its_only_row"


async def test_a_quantity_in_tonnes_is_the_row_net_mass(tmp_path: Path) -> None:
    ingested = await ingest_file(invoice_pdf(), "invoice.pdf", LocalDiskStorage(tmp_path / "f"))
    document = DocumentPages(
        document_id=f"{ingested.file.sha256}:1-1",
        doc_type="commercial_invoice",
        file_id=ingested.file.file_id,
        file_sha256=ingested.file.sha256,
        pages=ingested.pages,
    )
    tonnes = row("p1L6", "Granules", "1,226", "18.240,00")
    tonnes["quantity"] = {"value": "1,226", "unit": "t", "line": "p1L6", "unit_line": "p1L6"}
    answer = ANSWER | {"rows": [tonnes, row("p1L4", "Ball valve DN50", "240", "18.240,00")]}
    client = LlmClient(Scripted(answer), FileRecorder(tmp_path / "rec"), RecordingMode.LIVE)
    result = await extract_invoice(document, client, model="test-model")
    net = [o for o in result.observations if o.field_key == "row.net_mass_kg"]
    assert [o.normalized_value for o in net] == ["1226"]  # the PCS row gets none
    assert net[0].derivation is not None
    assert net[0].derivation.operation == "row_quantity_in_mass_unit"


async def test_a_mass_in_a_unit_nobody_can_read_never_becomes_kilograms(tmp_path: Path) -> None:
    """Zentner ("Ztr", 50 or 100 kg) is not in the lexicon: 1,226 must not become 1.226 kg."""
    ingested = await ingest_file(invoice_pdf(), "invoice.pdf", LocalDiskStorage(tmp_path / "f"))
    document = DocumentPages(
        document_id=f"{ingested.file.sha256}:1-1",
        doc_type="commercial_invoice",
        file_id=ingested.file.file_id,
        file_sha256=ingested.file.sha256,
        pages=ingested.pages,
    )
    gross = {"value": "1,226", "unit": "Ztr", "line": "p1L6", "unit_line": "p1L6"}
    header = ANSWER["header"] | {"gross_mass": gross}  # type: ignore[operator]
    answer = ANSWER | {"header": header, "rows": [row("p1L4", "Ball valve", "240", "18.240,00")]}
    client = LlmClient(Scripted(answer), FileRecorder(tmp_path / "rec"), RecordingMode.LIVE)
    result = await extract_invoice(document, client, model="test-model")
    keys = {o.field_key: o for o in result.observations}
    assert "header.gross_mass_kg" not in keys
    assert "row.gross_mass_kg" not in keys
    assert keys["header.gross_mass_kg.unit_unread"].raw_value == "1,226 Ztr"

    info = DocumentInfo(
        document_id=document.document_id,
        doc_type="commercial_invoice",
        decimal_separator=result.decimal_separator,
    )
    state = project(
        ProjectionInputs(
            documents=(info,),
            observations=result.observations,
            commands=(),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )
    assert state.draft.header["gross_mass_kg"].status is FieldStatus.MISSING
    (line,) = state.draft.lines
    assert line.fields["gross_mass_kg"].value is None  # the only row's default is not taken
    found = {f.finding_id: f for f in state.findings if f.rule_id == "MASS-04"}
    line_target = f"lines[{line.line_key}].gross_mass_kg"
    assert set(found) == {"MASS-04:header.gross_mass_kg", f"MASS-04:{line_target}"}
    assert found["MASS-04:header.gross_mass_kg"].params["printed"] == "1,226 Ztr"


async def test_a_quantity_in_bags_is_the_row_package_count(tmp_path: Path) -> None:
    ingested = await ingest_file(invoice_pdf(), "invoice.pdf", LocalDiskStorage(tmp_path / "f"))
    document = DocumentPages(
        document_id=f"{ingested.file.sha256}:1-1",
        doc_type="commercial_invoice",
        file_id=ingested.file.file_id,
        file_sha256=ingested.file.sha256,
        pages=ingested.pages,
    )
    bags = row("p1L4", "Ball valve DN50", "240", "18.240,00")
    bags["quantity"] = {"value": "240", "unit": "bags", "line": "p1L4", "unit_line": "p1L4"}
    answer = ANSWER | {"rows": [bags]}
    client = LlmClient(Scripted(answer), FileRecorder(tmp_path / "rec"), RecordingMode.LIVE)
    result = await extract_invoice(document, client, model="test-model")
    counts = [o for o in result.observations if o.field_key == "row.packages_count"]
    assert [o.raw_value for o in counts] == ["240"]  # the row's own count, not the invoice's
    assert counts[0].derivation is not None
    assert counts[0].derivation.operation == "row_quantity_in_packages"


async def test_a_unit_in_the_column_heading_is_cited_on_the_heading(tmp_path: Path) -> None:
    ingested = await ingest_file(invoice_pdf(), "invoice.pdf", LocalDiskStorage(tmp_path / "f"))
    document = DocumentPages(
        document_id=f"{ingested.file.sha256}:1-1",
        doc_type="commercial_invoice",
        file_id=ingested.file.file_id,
        file_sha256=ingested.file.sha256,
        pages=ingested.pages,
    )
    heading = row("p1L4", "Ball valve DN50", "240", "18.240,00")
    heading["quantity"] = {"value": "240", "unit": "t", "line": "p1L4", "unit_line": "p1L8"}
    client = LlmClient(Scripted(ANSWER | {"rows": [heading]}), FileRecorder(tmp_path / "rec"),
                       RecordingMode.LIVE)  # fmt: skip
    result = await extract_invoice(document, client, model="test-model")
    by_key = {o.field_key: o for o in result.observations if o.row_id is not None}
    unit = by_key["row.unit"]
    assert unit.raw_value == "t"
    assert unit.source.line_ids[0].endswith(":L8")
    assert unit.confidence == Decimal("0.95")  # verified on the heading, not on p1L4
    assert by_key["row.net_mass_kg"].normalized_value == "240000"
    assert by_key["row.net_mass_kg"].confidence == Decimal("0.95")


async def test_a_unit_on_an_invented_line_is_not_used(tmp_path: Path) -> None:
    ingested = await ingest_file(invoice_pdf(), "invoice.pdf", LocalDiskStorage(tmp_path / "f"))
    document = DocumentPages(
        document_id=f"{ingested.file.sha256}:1-1",
        doc_type="commercial_invoice",
        file_id=ingested.file.file_id,
        file_sha256=ingested.file.sha256,
        pages=ingested.pages,
    )
    invented = row("p1L4", "Ball valve DN50", "240", "18.240,00")
    invented["quantity"] = {"value": "240", "unit": "t", "line": "p1L4", "unit_line": "p9L9"}
    client = LlmClient(Scripted(ANSWER | {"rows": [invented]}), FileRecorder(tmp_path / "rec"),
                       RecordingMode.LIVE)  # fmt: skip
    result = await extract_invoice(document, client, model="test-model")
    keys = {o.field_key for o in result.observations if o.row_id is not None}
    assert "row.unit" not in keys
    assert "row.quantity: cited unit line p9L9 does not exist" in result.problems
    net = [o for o in result.observations if o.field_key == "row.net_mass_kg"]
    assert all(o.derivation is None or o.derivation.operation != "row_quantity_in_mass_unit"
               for o in net)  # fmt: skip


async def test_adjustments_are_observed_as_printed(tmp_path: Path) -> None:
    ingested = await ingest_file(invoice_pdf(), "invoice.pdf", LocalDiskStorage(tmp_path / "f"))
    document = DocumentPages(
        document_id=f"{ingested.file.sha256}:1-1",
        doc_type="commercial_invoice",
        file_id=ingested.file.file_id,
        file_sha256=ingested.file.sha256,
        pages=ingested.pages,
    )
    credit = {
        "label": {"value": "Total", "line": "p1L7"},
        "kind": "deduction",
        "amount": {"value": "48.320,00", "currency": "EUR", "line": "p1L7"},
    }
    answer = ANSWER | {"adjustments": [credit]}
    client = LlmClient(Scripted(answer), FileRecorder(tmp_path / "rec"), RecordingMode.LIVE)
    result = await extract_invoice(document, client, model="test-model")
    found = [o for o in result.observations if o.field_key == "adjustment.deduction"]
    assert [(o.raw_value, o.row_id is not None) for o in found] == [("48.320,00", True)]


async def test_an_origin_statement_is_observed_with_the_invoice_reference(
    tmp_path: Path,
) -> None:
    ingested = await ingest_file(invoice_pdf(), "invoice.pdf", LocalDiskStorage(tmp_path / "f"))
    document = DocumentPages(
        document_id=f"{ingested.file.sha256}:1-1",
        doc_type="commercial_invoice",
        file_id=ingested.file.file_id,
        file_sha256=ingested.file.sha256,
        pages=ingested.pages,
    )
    statement = {"value": "The exporter of the products covered by this", "line": "p1L9"}
    header = ANSWER["header"] | {"origin_statement": statement}  # type: ignore[operator]
    client = LlmClient(
        Scripted(ANSWER | {"header": header}), FileRecorder(tmp_path / "rec"), RecordingMode.LIVE
    )
    result = await extract_invoice(document, client, model="test-model")
    found = {o.field_key: o.raw_value for o in result.observations}
    assert found["document.origin_statement"] == statement["value"]
    assert found["document.number"] == "2024-118"


async def test_same_document_gives_same_observations_and_row_ids(tmp_path: Path) -> None:
    ingested = await ingest_file(invoice_pdf(), "invoice.pdf", LocalDiskStorage(tmp_path / "f"))
    document = DocumentPages(
        document_id=f"{ingested.file.sha256}:1-1",
        doc_type="commercial_invoice",
        file_id=ingested.file.file_id,
        file_sha256=ingested.file.sha256,
        pages=ingested.pages,
    )
    live = LlmClient(Scripted(), FileRecorder(tmp_path / "rec"), RecordingMode.LIVE)
    replay = LlmClient(Scripted(), FileRecorder(tmp_path / "rec"), RecordingMode.REPLAY)
    first = await extract_invoice(document, live, model="test-model")
    second = await extract_invoice(document, replay, model="test-model")
    assert [o.observation_id for o in first.observations] == [
        o.observation_id for o in second.observations
    ]


MIXED_LINES = [
    "COMMERCIAL INVOICE No 7336",  # p1L1
    "Ball valve DN50 240 PCS 18,240.00 USD",  # p1L2
    "Net weight 22.000 KG",  # p1L3
    "Gross weight 22.640,50 KG",  # p1L4
    "Total 18,240.00 USD",  # p1L5
]


def mixed_answer(gross: bool) -> dict[str, object]:
    """Amounts printed US-style, weights EU-style (common on Turkish and Balkan invoices)."""
    header = ANSWER["header"] | {  # type: ignore[operator]
        "invoice_number": {"value": "7336", "line": "p1L1"},
        "currency": {"value": "USD", "line": "p1L5"},
        "total_amount": {"value": "18,240.00", "currency": "USD", "line": "p1L5"},
        "incoterm": None, "incoterm_place": None, "country_of_origin": None,
        "packages_count": None,
        "net_mass": {"value": "22.000", "unit": "KG", "line": "p1L3", "unit_line": "p1L3"},
        "gross_mass": (
            {"value": "22.640,50", "unit": "KG", "line": "p1L4", "unit_line": "p1L4"}
            if gross else None
        ),
    }  # fmt: skip
    goods = row("p1L2", "Ball valve DN50", "240", "18,240.00")
    goods["amount"] = {"value": "18,240.00", "currency": "USD", "line": "p1L2"}
    return ANSWER | {"decimal_separator": ".", "header": header, "rows": [goods]}


async def mixed_draft(tmp_path: Path, gross: bool) -> tuple[list[Observation], DraftState]:
    pdf = text_pdf(MIXED_LINES)
    ingested = await ingest_file(pdf, "invoice.pdf", LocalDiskStorage(tmp_path / "f"))
    document = DocumentPages(
        document_id=f"{ingested.file.sha256}:1-1",
        doc_type="commercial_invoice",
        file_id=ingested.file.file_id,
        file_sha256=ingested.file.sha256,
        pages=ingested.pages,
    )
    client = LlmClient(
        Scripted(mixed_answer(gross)), FileRecorder(tmp_path / "rec"), RecordingMode.LIVE
    )
    result = await extract_invoice(document, client, model="test-model")
    info = DocumentInfo(
        document_id=document.document_id,
        doc_type="commercial_invoice",
        decimal_separator=result.decimal_separator,
    )
    state = project(
        ProjectionInputs(
            documents=(info,),
            observations=result.observations,
            commands=(),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )
    return list(result.observations), state


async def test_weights_settle_their_own_separator_apart_from_the_amounts(
    tmp_path: Path,
) -> None:
    observations, state = await mixed_draft(tmp_path, gross=True)
    net = next(o for o in observations if o.field_key == "row.net_mass_kg")
    assert (net.normalized_value, net.ambiguous_number) == ("22000", False)
    assert net.confidence == Decimal("0.95")
    first = state.draft.lines[0]
    assert first.fields["net_mass_kg"].value == Decimal(22000)
    assert first.fields["gross_mass_kg"].value == Decimal("22640.50")
    assert first.fields["amount"].value == Decimal("18240.00")
    assert not [f for f in state.findings if f.rule_id == "NUM-01"]


async def test_a_weight_nothing_settles_is_read_but_never_automatic(tmp_path: Path) -> None:
    observations, state = await mixed_draft(tmp_path, gross=False)
    net = next(o for o in observations if o.field_key == "row.net_mass_kg")
    assert net.ambiguous_number  # 22.000 KG: 22 kg or 22 000 kg; the amounts can't tell
    assert net.confidence == Decimal("0.50")
    field = state.draft.lines[0].fields["net_mass_kg"]
    assert field.status is FieldStatus.CHECK
    found = [f for f in state.findings if f.rule_id == "NUM-01"]
    assert [f.params["value"] for f in found] == ["22.000"]
    assert state.draft.lines[0].fields["amount"].value == Decimal("18240.00")
