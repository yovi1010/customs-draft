"""Transport-document extraction in-process: PDF -> ingest -> extract (scripted model)."""

import json
from pathlib import Path

import pytest
from pdf_fixtures import text_pdf

from docuai.core.recording import FileRecorder, RecordingMode
from docuai.extract.evidence import DocumentPages
from docuai.extract.schemas.cited import Cited
from docuai.extract.schemas.transport import TransportHeader
from docuai.extract.transport import dispatch_source, extract_transport
from docuai.ingest.service import ingest_file
from docuai.ingest.storage import LocalDiskStorage
from docuai.llm.client import LlmClient
from docuai.llm.interface import LlmCompletion, LlmRequest, Usage

LINES = [
    "INTERNATIONAL CONSIGNMENT NOTE CMR",  # p1L1
    "1 Sender ACME LTD ISTANBUL / TURKEY",  # p1L2
    "4 Place and date of taking over the goods Ort ISTANBUL Land TURKEY 12.02.2024",  # p1L3
    "7 Number of packages 8 Method of packing 11 Gross weight in kg",  # p1L4
    "18 BIGBAGS PVC GRANULES 22.840,00",  # p1L5
]

ANSWER = {
    "decimal_separator": ",",
    "header": {
        "taking_over_place": {"value": "ISTANBUL", "line": "p1L3"},
        "taking_over_country": {"value": "TURKEY", "line": "p1L3"},
        "loading_place": None,
        "loading_country": None,
        "gross_mass": {"value": "22.840,00", "unit": "kg", "line": "p1L5", "unit_line": "p1L4"},
        "packages_count": {"value": "18", "line": "p1L5"},
        "packages_kind": {"value": "BIGBAGS", "line": "p1L5"},
        "shipper": None,
        "consignee": None,
    },
}


class Scripted:
    name = "scripted"
    supported_params = frozenset({"max_output_tokens"})

    async def complete(self, request: LlmRequest) -> LlmCompletion:
        return LlmCompletion(text=json.dumps(ANSWER), usage=Usage())


async def test_cmr_dispatch_country_and_totals(tmp_path: Path) -> None:
    ingested = await ingest_file(text_pdf(LINES), "cmr.pdf", LocalDiskStorage(tmp_path / "f"))
    document = DocumentPages(
        document_id=f"{ingested.file.sha256}:1-1",
        doc_type="cmr",
        file_id=ingested.file.file_id,
        file_sha256=ingested.file.sha256,
        pages=ingested.pages,
    )
    client = LlmClient(Scripted(), FileRecorder(tmp_path / "rec"), RecordingMode.LIVE)
    result = await extract_transport(document, client, model="test-model")
    assert result.problems == ()
    by_key = {o.field_key: o for o in result.observations}
    assert by_key["header.country_of_dispatch"].raw_value == "TURKEY"
    assert by_key["header.gross_mass_kg"].normalized_value == "22840"  # unit from the heading
    assert by_key["header.packages_count"].raw_value == "18"
    assert by_key["header.packages_kind"].raw_value == "BIGBAGS"


def cited(value: str | None) -> Cited | None:
    return Cited(value=value, line="p1L1") if value is not None else None


def header(place: str | None, country: str | None, loading: str | None) -> TransportHeader:
    return TransportHeader(
        taking_over_place=cited(place), taking_over_country=cited(country),
        loading_place=cited(loading), loading_country=None,
        gross_mass=None, packages_count=None, packages_kind=None, shipper=None, consignee=None,
    )  # fmt: skip


@pytest.mark.parametrize(
    ("place", "country", "loading", "chosen"),
    [
        ("GAZİANTEP/TURKEY", None, None, "GAZİANTEP/TURKEY"),  # country written with the place
        ("ISTANBUL", "TÜRKİYE", None, "TÜRKİYE"),  # country printed apart
        ("ANTWERP", None, "MERSIN/TURKEY", "MERSIN/TURKEY"),  # no country at taking over
        ("ISTANBUL", None, "HAYDARPASA", None),  # no country anywhere: not guessed
    ],
)  # fmt: skip
def test_dispatch_is_the_first_place_with_a_readable_country(
    place: str | None, country: str | None, loading: str | None, chosen: str | None
) -> None:
    source = dispatch_source(header(place, country, loading))
    assert (source.value if source else None) == chosen
