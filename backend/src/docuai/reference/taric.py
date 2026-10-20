"""The EU TARIC (public): the goods nomenclature and the measures, by date.

The nomenclature comes from the chapter trees the TARIC consultation site publishes (one
file per chapter and date, reference/nomenclature.py); the measures come from the SOAP web
service's goodsMeasForWs (the measures for a code, origin and date). Calls go through the
recorder like every provider call, so tests and corpus replays never touch the network
and a repeated lookup is a cache hit. The SOAP service rejects requests without SOAP
headers, so they are always sent.
"""

import asyncio
from datetime import date
from decimal import Decimal, InvalidOperation

import httpx
from lxml import etree
from pydantic import JsonValue

from docuai.core.recording import Recorder, RecordingMode, recorded_call
from docuai.core.retry import ProviderError, RetryPolicy, with_retries
from docuai.draft.taric import Measure
from docuai.reference.nomenclature import ChapterTree, NomenclatureFormatError, chapter_tree

URL = "https://ec.europa.eu/taxation_customs/dds2/taric/services/goods"
TREE_URL = (
    "https://ec.europa.eu/taxation_customs/dds2/taric/nomenclaturetree/"
    "nomenclaturetree_en_{date}_{chapter}_en.js"
)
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


LIVE_CALLS = 8  # at most this many requests to the service at once (probes come in batches)

# Responses come from the network: no entity expansion, no network access while parsing.
_PARSER = etree.XMLParser(resolve_entities=False, no_network=True)


class TaricClient:
    def __init__(
        self,
        *,
        recorder: Recorder,
        mode: RecordingMode,
        url: str = URL,
        tree_url: str = TREE_URL,
        retry: RetryPolicy | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._recorder = recorder
        self._mode = mode
        self._url = url
        self._tree_url = tree_url
        self._retry = retry or RetryPolicy(call_timeout_s=30)
        self._transport = transport
        self._gate = asyncio.Semaphore(LIVE_CALLS)
        self._trees: dict[tuple[str, date], ChapterTree] = {}

    async def chapter(self, chapter: str, on: date) -> ChapterTree:
        """The chapter's nomenclature on that date (one download, cached like every call)."""
        key = (chapter, on)
        if key not in self._trees:
            self._trees[key] = await self._chapter(chapter, on)
        return self._trees[key]

    async def _chapter(self, chapter: str, on: date) -> ChapterTree:
        request: JsonValue = {"op": "nomenclature", "chapter": chapter, "date": on.isoformat()}

        async def live() -> JsonValue:
            url = self._tree_url.format(date=on.strftime("%Y%m%d"), chapter=chapter)
            async with self._gate, httpx.AsyncClient(transport=self._transport) as client:
                response = await with_retries(
                    self._retry,
                    lambda: client.get(
                        url, headers={"User-Agent": HEADERS["User-Agent"]},
                        timeout=self._retry.call_timeout_s,
                    ),
                )  # fmt: skip
            return {"script": response.text}

        stored = await recorded_call(
            self._recorder, self._mode, kind="taric", request=request, call=live
        )
        script = stored.get("script") if isinstance(stored, dict) else None
        if not isinstance(script, str):
            raise ProviderError("TARIC chapter recording has no script")
        try:
            return chapter_tree(script, chapter, on.isoformat())
        except NomenclatureFormatError as error:
            raise ProviderError(f"TARIC chapter {chapter}: {error}") from error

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
            async with self._gate, httpx.AsyncClient(transport=self._transport) as client:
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
