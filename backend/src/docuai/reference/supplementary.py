"""Supplementary units from the UK Trade Tariff's Northern Ireland (XI) service (public, no key).

The EU TARIC web service doesn't return the supplementary-unit measure (109); the XI
tariff applies the EU tariff in Northern Ireland and does (decided 2026-10-18 until EU bulk
data is available; UK public sector information, Open Government Licence v3.0). Only the
unit is recorded, not the whole commodity document. A code the service doesn't know gives
None ("unknown"), which is not the same as "no unit required".
"""

from datetime import date

import httpx
from pydantic import BaseModel, JsonValue

from docuai.core.recording import Recorder, RecordingMode, recorded_call
from docuai.core.retry import ProviderError, RetryPolicy, with_retries
from docuai.draft.taric import SupplementaryUnit

URL = "https://www.trade-tariff.service.gov.uk/xi/api/v2/commodities"
SOURCE = "UK Trade Tariff (XI)"
SUPPLEMENTARY_UNIT = "109"


class SupplementaryClient:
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

    async def unit(self, code: str, on: date) -> SupplementaryUnit | None:
        async def live() -> JsonValue:
            async with httpx.AsyncClient(transport=self._transport) as client:
                try:
                    response = await with_retries(
                        self._retry,
                        lambda: client.get(
                            f"{self._url}/{code}",
                            params={"as_of": on.isoformat()},
                            headers={"Accept": "application/json"},
                            timeout=self._retry.call_timeout_s,
                        ),
                    )
                except ProviderError as exc:
                    if exc.status == 404:
                        return {"found": False, "units": []}
                    raise
            return {"found": True, "units": _units(response.json())}

        request: JsonValue = {"op": "supplementary_unit", "code": code, "date": on.isoformat()}
        stored = await recorded_call(
            self._recorder, self._mode, kind="xi", request=request, call=live
        )
        answer = _Stored.model_validate(stored)
        if not answer.found:
            return None
        return SupplementaryUnit(
            code=code,
            reference_date=on.isoformat(),
            unit=answer.units[0] if answer.units else None,
            source=SOURCE,
        )


class _Stored(BaseModel):
    found: bool
    units: list[str]


class _Ref(BaseModel):
    type: str
    id: str


class _Relation(BaseModel):
    data: _Ref | list[_Ref] | None = None

    @property
    def refs(self) -> list[_Ref]:
        return self.data if isinstance(self.data, list) else [self.data] if self.data else []


class _Item(BaseModel):
    type: str
    id: str
    attributes: dict[str, JsonValue] = {}
    relationships: dict[str, _Relation] = {}


class _Document(BaseModel):
    included: list[_Item] = []


def _units(document: JsonValue) -> list[JsonValue]:
    """The measurement units of the commodity's 109 measures, from the JSON:API document."""
    included = _Document.model_validate(document).included
    components = {(x.type, x.id): x.attributes for x in included if x.type == "measure_component"}
    found: list[JsonValue] = []
    for item in included:
        kind = item.relationships.get("measure_type")
        if (
            item.type != "measure"
            or kind is None
            or [r.id for r in kind.refs] != [SUPPLEMENTARY_UNIT]
        ):
            continue
        parts = item.relationships.get("measure_components")
        for ref in parts.refs if parts is not None else []:
            unit = components.get((ref.type, ref.id), {}).get("measurement_unit_code")
            if isinstance(unit, str) and unit not in found:
                found.append(unit)
    return found
