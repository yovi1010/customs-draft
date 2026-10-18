"""Supplementary units replayed from recorded UK Trade Tariff (XI) answers (no network)."""

from datetime import date
from pathlib import Path

import pytest

from docuai.core.recording import FileRecorder, RecordingMode
from docuai.reference.supplementary import SupplementaryClient

ON = date(2026, 10, 15)
CLIENT = SupplementaryClient(
    recorder=FileRecorder(Path(__file__).parent / "recordings"), mode=RecordingMode.REPLAY
)


@pytest.mark.parametrize(
    ("code", "unit"),
    [
        ("6403999310", "NPR"),  # sports footwear: pairs
        ("8471300000", "NAR"),  # portable computers: number of items
        ("3904100080", None),  # PVC: no supplementary unit
    ],
)
async def test_the_required_unit_is_read(code: str, unit: str | None) -> None:
    found = await CLIENT.unit(code, ON)
    assert found is not None
    assert (found.unit, found.source) == (unit, "UK Trade Tariff (XI)")


async def test_a_code_the_service_doesnt_know_is_unknown_not_unit_free() -> None:
    assert await CLIENT.unit("2204219300", ON) is None
