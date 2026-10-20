"""TARIC lookups replayed from recorded EU TARIC answers (no network in tests)."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from docuai.core.recording import CallRecord, FileRecorder, RecordingMissingError, RecordingMode
from docuai.reference.completion import heading_codes, lookup_code
from docuai.reference.taric import TaricClient

ON = date(2026, 9, 15)
RECORDINGS = FileRecorder(Path(__file__).parent / "recordings")
CLIENT = TaricClient(recorder=RECORDINGS, mode=RecordingMode.REPLAY)


class CountingRecorder:
    def __init__(self) -> None:
        self.calls = 0

    async def get(self, kind: str, key: str) -> CallRecord | None:
        self.calls += 1
        return await RECORDINGS.get(kind, key)

    async def put(self, record: CallRecord) -> None:
        raise AssertionError("replay only")


@pytest.mark.parametrize(
    ("printed", "status", "code"),
    [
        ("390410", "ambiguous", None),  # 2026: four TARIC subdivisions, two of them not round
        ("390320", "completed", "3903200000"),  # HS6 with one CN8 and no subdivision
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
    assert [c.code for c in lookup.candidates] == [
        "3904100015", "3904100025", "3904100080", "3904100085"
    ]  # fmt: skip
    assert lookup.candidates[0].description == (
        "In the form of granules, for use in certain types of aircraft: "
        "Suspension polyvinylchloride (\u2018S-PVC\u2019), not mixed with any other substance"
    )


@pytest.mark.parametrize(
    ("printed", "codes"),
    [
        ("220300", ["2203000100", "2203000900", "2203001000"]),  # beer: 2203 00 01 / 09 / 10
        ("151211", ["1512111000", "1512119100", "1512119900"]),  # 1512 11 91 / 99
    ],
)
async def test_a_subheading_finds_codes_with_endings_that_are_not_round(
    printed: str, codes: list[str]
) -> None:
    lookup = await lookup_code(CLIENT, printed, ON)
    assert (lookup.status, [c.code for c in lookup.candidates]) == ("ambiguous", codes)


async def test_a_heading_lists_its_declarable_codes() -> None:
    assert [c.code for c in await heading_codes(CLIENT, "2203", ON)] == [
        "2203000100", "2203000900", "2203001000"
    ]  # fmt: skip
    assert [c.code for c in await heading_codes(CLIENT, "6806", ON)] == [
        "6806100000", "6806201000", "6806209000", "6806900000"
    ]  # fmt: skip


async def test_one_download_per_chapter_and_date() -> None:
    recorder = CountingRecorder()
    client = TaricClient(recorder=recorder, mode=RecordingMode.REPLAY)
    await lookup_code(client, "151211", ON)
    assert recorder.calls == 1
    recorder.calls = 0
    await lookup_code(client, "3904100000", ON)
    assert recorder.calls == 1


async def test_codes_outside_the_chapters_are_not_asked_for() -> None:
    recorder = CountingRecorder()
    client = TaricClient(recorder=recorder, mode=RecordingMode.REPLAY)
    lookup = await lookup_code(client, "7700000000", ON)
    assert (lookup.status, recorder.calls) == ("not_found", 0)


async def test_measures_carry_duty_rates() -> None:
    measures = await CLIENT.measures("8481808190", "TR", ON)
    rates = {m.measure_type: m.ad_valorem_percent for m in measures}
    assert rates["103"] == Decimal("2.200")  # third country duty
    assert rates["106"] == Decimal("0.000")  # EU-Turkey customs union
    assert any(m.measure_type == "107" and m.ad_valorem_percent is None for m in measures)


async def test_an_unrecorded_lookup_is_never_a_silent_live_call() -> None:
    with pytest.raises(RecordingMissingError):
        await CLIENT.chapter("39", date(2001, 1, 1))
