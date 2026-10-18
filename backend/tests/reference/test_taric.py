"""TARIC lookups replayed from recorded EU TARIC answers (no network in tests)."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from docuai.core.recording import FileRecorder, RecordingMissingError, RecordingMode
from docuai.reference.completion import lookup_code
from docuai.reference.taric import TaricClient

ON = date(2026, 9, 15)
CLIENT = TaricClient(
    recorder=FileRecorder(Path(__file__).parent / "recordings"), mode=RecordingMode.REPLAY
)


@pytest.mark.parametrize(
    ("printed", "status", "code"),
    [
        ("390410", "completed", "3904100080"),  # HS6: its CN8, then the TARIC subdivision
        ("3903 11 00", "completed", "3903110000"),  # CN8 without subdivision: "00"
        ("68062090", "completed", "6806209000"),
        ("8481808190", "valid", "8481808190"),
        ("3904100000", "invalid", None),  # exists, not declarable: has subdivisions
        ("1234567890", "not_found", None),
    ],
)
async def test_printed_codes_are_checked_and_completed(
    printed: str, status: str, code: str | None
) -> None:
    lookup = await lookup_code(CLIENT, printed, ON)
    assert (lookup.status, lookup.code) == (status, code)


async def test_an_invalid_code_offers_its_declarable_subdivisions() -> None:
    lookup = await lookup_code(CLIENT, "3904100000", ON)
    assert [c.code for c in lookup.candidates] == ["3904100080"]
    assert lookup.candidates[0].description


async def test_measures_carry_duty_rates() -> None:
    measures = await CLIENT.measures("8481808190", "TR", ON)
    rates = {m.measure_type: m.ad_valorem_percent for m in measures}
    assert rates["103"] == Decimal("2.200")  # third country duty
    assert rates["106"] == Decimal("0.000")  # EU-Turkey customs union
    assert any(m.measure_type == "107" and m.ad_valorem_percent is None for m in measures)


async def test_an_unrecorded_lookup_is_never_a_silent_live_call() -> None:
    with pytest.raises(RecordingMissingError):
        await CLIENT.describe("9999999999", ON)
