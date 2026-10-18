"""The EU TARIC web service (SOAP, public): goods descriptions and measures by date.

Two operations exist: goodsDescrForWs (does a code exist, is it declarable, its text)
and goodsMeasForWs (the measures for a code, origin and date). Calls go through the
recorder like every provider call, so tests and corpus replays never touch the network
and a repeated lookup is a cache hit. The service rejects requests without SOAP headers,
so they are always sent.
"""

from datetime import date
from decimal import Decimal, InvalidOperation

import httpx
from lxml import etree
from pydantic import BaseModel, ConfigDict, JsonValue

from docuai.core.recording import Recorder, RecordingMode, recorded_call
from docuai.core.retry import ProviderError, RetryPolicy, with_retries
from docuai.draft.taric import GoodsCode

URL = "https://ec.europa.eu/taxation_customs/dds2/taric/services/goods"
NAMESPACE = "http://goodsNomenclatureForWS.ws.taric.dds.s/"
HEADERS = {
    "Content-Type": "text/xml;charset=UTF-8",
    "SOAPAction": '""',
    "Accept": "text/xml, application/soap+xml, */*",
    "User-Agent": "Mozilla/5.0 (compatible; DocuAI/0.1)",
}
ENVELOPE = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" '
    f'xmlns:goo="{NAMESPACE}"><soapenv:Header/><soapenv:Body>{{body}}</soapenv:Body>'
    "</soapenv:Envelope>"
)


# Responses come from the network: no entity expansion, no network access while parsing.
_PARSER = etree.XMLParser(resolve_entities=False, no_network=True)


class Measure(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    measure_type: str  # e.g. 103 third country duty, 106 customs union, 109 supplementary unit
    description: str
    duty_rate: str | None  # as TARIC writes it, e.g. "2.200 % " or "1000 p/st"
    ad_valorem_percent: Decimal | None  # when duty_rate is a plain percentage
    additional_code: str | None


class TaricClient:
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

    async def describe(self, code: str, on: date) -> GoodsCode | None:
        """The code's description and declarability; None when TARIC doesn't know it."""
        body = (
            f"<goo:goodsDescrForWs><goo:goodsCode>{code}</goo:goodsCode>"
            f"<goo:languageCode>en</goo:languageCode>"
            f"<goo:referenceDate>{on.isoformat()}</goo:referenceDate></goo:goodsDescrForWs>"
        )
        root = await self._call({"op": "describe", "code": code, "date": on.isoformat()}, body)
        data = root.find(".//data")
        description = data.findtext("description") if data is not None else None
        if data is None or description is None:
            return None
        declarable = (data.findtext("declarable") or "").strip() == "true"
        return GoodsCode(code=code, description=description.strip(), declarable=declarable)

    async def measures(self, code: str, origin: str, on: date) -> tuple[Measure, ...]:
        body = (
            f"<goo:goodsMeasForWs><goo:goodsCode>{code}</goo:goodsCode>"
            f"<goo:countryCode>{origin}</goo:countryCode>"
            f"<goo:referenceDate>{on.isoformat()}</goo:referenceDate>"
            "<goo:tradeMovement>I</goo:tradeMovement></goo:goodsMeasForWs>"
        )
        request: JsonValue = {
            "op": "measures", "code": code, "origin": origin, "date": on.isoformat()
        }  # fmt: skip
        root = await self._call(request, body)
        return tuple(_measure(element) for element in root.iter("measure"))

    async def _call(self, request: JsonValue, body: str) -> etree._Element:
        async def live() -> JsonValue:
            async with httpx.AsyncClient(transport=self._transport) as client:
                response = await with_retries(
                    self._retry,
                    lambda: client.post(
                        self._url,
                        content=ENVELOPE.format(body=body),
                        headers=HEADERS,
                        timeout=self._retry.call_timeout_s,
                    ),
                )
            if not response.text.lstrip().startswith("<?xml"):
                raise ProviderError("TARIC answered without SOAP XML (blocked or redirected)")
            return {"xml": response.text}

        stored = await recorded_call(
            self._recorder, self._mode, kind="taric", request=request, call=live
        )
        xml = stored.get("xml") if isinstance(stored, dict) else None
        if not isinstance(xml, str):
            raise ProviderError("TARIC recording has no XML")
        return etree.fromstring(xml.encode("utf-8"), parser=_PARSER)


def _measure(element: etree._Element) -> Measure:
    kind = element.find("measure_type")
    rate = element.findtext("duty_rate")
    return Measure(
        measure_type=(kind.findtext("measure_type") if kind is not None else None) or "",
        description=((kind.findtext("description") if kind is not None else None) or "").strip(),
        duty_rate=rate.strip() if rate else None,
        ad_valorem_percent=_percent(rate),
        additional_code=element.findtext(".//additional_code"),
    )


def _percent(rate: str | None) -> Decimal | None:
    """'2.200 % ' -> 2.200; anything else (specific or compound duties) -> None."""
    if rate is None:
        return None
    number, _, unit = rate.strip().partition(" ")
    if unit.strip() != "%":
        return None
    try:
        return Decimal(number)
    except InvalidOperation:
        return None
