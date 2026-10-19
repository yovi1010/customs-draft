"""TARIC measure conditions that ask for documents, from the UK Trade Tariff (XI) service.

The EU TARIC web service returns measures without their conditions; the XI tariff applies
the EU tariff in Northern Ireland and returns them (the same source and licence as the
supplementary units, decided 2026-10-18 until EU bulk data is available). Only the EU
measures' conditions that name a document are recorded, with the countries each measure
covers, once per code and date; the origin is applied after the replay. Which conditions
are requirements, and which packet document is which code, the projection decides
(draft/conditions.py).
"""

from datetime import date

import httpx
from pydantic import BaseModel, JsonValue

from docuai.core.recording import Recorder, RecordingMode, recorded_call
from docuai.core.retry import ProviderError, RetryPolicy, with_retries
from docuai.draft.taric import Certificate, ConditionOption, ConditionSet, DocumentCondition
from docuai.reference.jsonapi import Document, Item
from docuai.reference.supplementary import SOURCE, URL


class _StoredMeasure(BaseModel):
    areas: list[str]  # the measure's geographical area and the countries it contains
    excluded: list[str]
    condition: DocumentCondition


class _Stored(BaseModel):
    found: bool
    measures: list[_StoredMeasure]


class ConditionsClient:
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

    async def conditions(self, code: str, origin: str, on: date) -> ConditionSet | None:
        """The document conditions for goods of ``origin``; None when XI doesn't know the code."""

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
                        return {"found": False, "measures": []}
                    raise
            measures = _measures(response.json())
            return {"found": True, "measures": [m.model_dump(mode="json") for m in measures]}

        request: JsonValue = {"op": "measure_conditions", "code": code, "date": on.isoformat()}
        stored = await recorded_call(
            self._recorder, self._mode, kind="xi", request=request, call=live
        )
        answer = _Stored.model_validate(stored)
        if not answer.found:
            return None
        return ConditionSet(
            code=code,
            origin=origin,
            reference_date=on.isoformat(),
            source=SOURCE,
            conditions=tuple(
                m.condition
                for m in answer.measures
                if origin in m.areas and origin not in m.excluded
            ),
        )


def _measures(document: JsonValue) -> list[_StoredMeasure]:
    """The import measures' document conditions, one per measure and condition code."""
    parsed = Document.model_validate(document)
    index = parsed.index()
    imports = {r.id for r in parsed.data.refs("import_measures")} if parsed.data else set()
    found: list[_StoredMeasure] = []
    for measure in parsed.included:
        if measure.type != "measure" or measure.id not in imports:
            continue
        if measure.text("origin") != "eu":
            continue  # a UK-only measure applied in Northern Ireland, not EU law
        conditions = [
            index[(r.type, r.id)]
            for r in measure.refs("measure_conditions")
            if (r.type, r.id) in index
        ]
        kind = next(iter(measure.refs("measure_type")), None)
        if kind is None or not any(c.text("document_code") for c in conditions):
            continue
        kind_item = index.get((kind.type, kind.id))
        areas = [
            area_id
            for ref in measure.refs("geographical_area")
            for area_id in [ref.id, *_children(index.get((ref.type, ref.id)))]
        ]
        excluded = [r.id for r in measure.refs("excluded_countries")]
        for options, otherwise, certificates in _groups(measure, conditions, index):
            found.append(
                _StoredMeasure(
                    areas=areas,
                    excluded=excluded,
                    condition=DocumentCondition(
                        measure_type=kind.id,
                        description=(kind_item.text("description") if kind_item else None) or "",
                        options=options,
                        otherwise=otherwise,
                        certificates=certificates,
                    ),
                )
            )
    return found


def _children(area: Item | None) -> list[str]:
    return [r.id for r in area.refs("children_geographical_areas")] if area is not None else []


type _Group = tuple[tuple[ConditionOption, ...], tuple[str, ...], tuple[Certificate, ...]]


def _groups(
    measure: Item, conditions: list[Item], index: dict[tuple[str, str], Item]
) -> list[_Group]:
    """Per condition code with a document: its options (permutations) and fallback actions."""
    by_id = {c.id: c for c in conditions}
    permutations: dict[str, list[list[Item]]] = {}
    for ref in measure.refs("measure_condition_permutation_groups"):
        group = index.get((ref.type, ref.id))
        code = group.text("condition_code") if group is not None else None
        if group is None or code is None:
            continue
        for p in group.refs("permutations"):
            item = index.get((p.type, p.id))
            refs = item.refs("measure_conditions") if item is not None else []
            permutations.setdefault(code, []).append([by_id[r.id] for r in refs if r.id in by_id])
    found: list[_Group] = []
    codes = dict.fromkeys(c.text("condition_code") or "" for c in conditions)
    for code in codes:
        members = [c for c in conditions if (c.text("condition_code") or "") == code]
        if not any(c.text("document_code") for c in members):
            continue
        options: list[ConditionOption] = []
        for permutation in permutations.get(code) or [[c] for c in members]:
            documents = tuple(d for c in permutation if (d := c.text("document_code")))
            unchecked = any(_threshold(c) for c in permutation)
            if documents or unchecked:
                option = ConditionOption(documents=documents, unchecked=unchecked)
                if option not in options:
                    options.append(option)
        otherwise = tuple(
            dict.fromkeys(
                c.text("action_code") or ""
                for c in members
                if not c.text("document_code") and not _threshold(c)
            )
        )
        certificates = {
            d: c.text("certificate_description") or ""
            for c in members
            if (d := c.text("document_code"))
        }
        found.append(
            (
                tuple(options),
                otherwise,
                tuple(Certificate(code=k, description=v) for k, v in certificates.items()),
            )
        )
    return found


def _threshold(condition: Item) -> bool:
    """A condition on an amount (price, quantity, weight) rather than on a document."""
    return condition.attributes.get("condition_duty_amount") is not None
