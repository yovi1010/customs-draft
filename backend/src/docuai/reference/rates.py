"""Customs exchange rates from the ECB (public data API, no key).

For a euro-area member state, the rate used for customs value in a month is the ECB
reference rate published on the penultimate Wednesday of the month before (Implementing
Regulation (EU) 2015/2447, Art. 146). When nothing was published that day (a holiday),
the latest rate before it is used. Calls go through the recorder, like every provider call.
"""

import csv
import io
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

import httpx
from pydantic import JsonValue

from docuai.core.recording import Recorder, RecordingMode, recorded_call
from docuai.core.retry import ProviderError, RetryPolicy, with_retries
from docuai.draft.valuation import ExchangeRate

URL = "https://data-api.ecb.europa.eu/service/data/EXR"
WEDNESDAY = 2
LOOKBACK_DAYS = 7  # a holiday Wednesday falls back to the days before it


def customs_rate_day(on: date) -> date:
    """The penultimate Wednesday of the month before ``on``'s month."""
    last = on.replace(day=1) - timedelta(days=1)
    last_wednesday = last - timedelta(days=(last.weekday() - WEDNESDAY) % 7)
    return last_wednesday - timedelta(days=7)


class RatesClient:
    def __init__(
        self,
        *,
        recorder: Recorder,
        mode: RecordingMode,
        url: str = URL,
        retry: RetryPolicy | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._recorder = recorder
        self._mode = mode
        self._url = url
        self._retry = retry or RetryPolicy(call_timeout_s=30)
        self._transport = transport

    async def customs_rate(self, currency: str, on: date) -> ExchangeRate | None:
        """Units of ``currency`` per euro for customs on ``on``; None when the ECB has none."""
        if currency == "EUR":
            return ExchangeRate(currency="EUR", per_eur=Decimal(1), published_on=None, source="")
        day = customs_rate_day(on)
        start = day - timedelta(days=LOOKBACK_DAYS)
        params = {"startPeriod": start.isoformat(), "endPeriod": day.isoformat()}

        async def live() -> str:
            async with httpx.AsyncClient(transport=self._transport) as client:
                try:
                    response = await with_retries(
                        self._retry,
                        lambda: client.get(
                            f"{self._url}/D.{currency}.EUR.SP00.A",
                            params={**params, "format": "csvdata"},
                            timeout=self._retry.call_timeout_s,
                        ),
                    )
                except ProviderError as exc:
                    if exc.status == 404:  # no rate for this currency in the window
                        return ""
                    raise
            return response.text

        request: JsonValue = {"op": "customs_rate", "currency": currency, **params}
        stored = await recorded_call(
            self._recorder, self._mode, kind="ecb", request=request, call=live
        )
        if not isinstance(stored, str):
            raise ProviderError("ECB recording is not CSV text")
        return _latest(stored, currency)


def _latest(text: str, currency: str) -> ExchangeRate | None:
    rows = [row for row in csv.DictReader(io.StringIO(text)) if row.get("OBS_VALUE")]
    if not rows:
        return None
    row = max(rows, key=lambda r: r["TIME_PERIOD"])
    try:
        value = Decimal(row["OBS_VALUE"])
    except InvalidOperation as exc:
        raise ProviderError(f"ECB rate {row['OBS_VALUE']!r} is not a number") from exc
    return ExchangeRate(
        currency=currency, per_eur=value, published_on=row["TIME_PERIOD"], source="ECB"
    )
