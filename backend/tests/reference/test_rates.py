"""Customs exchange rates replayed from recorded ECB answers (no network in tests)."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from docuai.core.recording import FileRecorder, RecordingMode
from docuai.reference.rates import RatesClient, customs_rate_day

CLIENT = RatesClient(
    recorder=FileRecorder(Path(__file__).parent / "recordings"), mode=RecordingMode.REPLAY
)


@pytest.mark.parametrize(
    ("on", "day"),
    [
        (date(2026, 10, 15), date(2026, 9, 23)),  # September ends on a Wednesday (the 30th)
        (date(2026, 10, 1), date(2026, 9, 23)),
        (date(2026, 3, 31), date(2026, 2, 18)),  # February's last Wednesday is the 25th
        (date(2026, 1, 5), date(2025, 12, 24)),  # into the year before
    ],
)
def test_the_rate_of_a_month_is_the_penultimate_wednesday_before_it(on: date, day: date) -> None:
    assert customs_rate_day(on) == day


async def test_a_published_rate_is_read() -> None:
    rate = await CLIENT.customs_rate("USD", date(2026, 10, 15))
    assert rate is not None
    assert (rate.currency, rate.published_on, rate.source) == ("USD", "2026-09-23", "ECB")
    assert rate.per_eur > 0


async def test_the_euro_needs_no_call_and_an_unknown_currency_has_no_rate() -> None:
    euro = await CLIENT.customs_rate("EUR", date(2026, 10, 15))
    assert euro is not None
    assert euro.per_eur == Decimal(1)
    assert await CLIENT.customs_rate("XXX", date(2026, 10, 15)) is None
