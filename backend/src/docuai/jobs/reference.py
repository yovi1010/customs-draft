"""The reference stage (ARCHITECTURE.md §8): TARIC answers and customs exchange rates.

Every code on the lines (chosen values and candidates, so a code the user typed is checked
too) is looked up on the declaration date; the answers go into the projection as
``code_lookups``. Lookups go through the call cache, so a repeat costs nothing. A lookup
that can't be made (service down, no recording) is left out: the draft then shows the
code as printed, without HS findings, rather than failing. Rates are fetched for the
invoice currencies (each invoice's own) and every supporting document's currency; a
missing rate shows as VAL-03. Measures are fetched for each line's declarable code (as
TARIC completed it) and origin, for the indicative duty, with the document conditions of
the same (code, origin) pairs (DOC-02), and the required supplementary unit for each
declarable code.
"""

import asyncio
import logging
from datetime import date

from pydantic import BaseModel, ConfigDict

from docuai.core.recording import RecordingMissingError
from docuai.core.retry import ProviderError
from docuai.draft.model import DraftState
from docuai.draft.taric import CodeLookup, ConditionSet, MeasureSet, SupplementaryUnit
from docuai.draft.valuation import ExchangeRate
from docuai.reference.completion import lookup_code
from docuai.reference.conditions import ConditionsClient
from docuai.reference.rates import RatesClient
from docuai.reference.supplementary import SupplementaryClient
from docuai.reference.taric import TaricClient

logger = logging.getLogger(__name__)


def codes_on_lines(state: DraftState) -> tuple[str, ...]:
    found: dict[str, None] = {}
    for line in state.draft.lines:
        field = line.fields.get("commodity_code")
        if field is None:
            continue
        values = [field.value, *(c.value for c in field.decision.candidates)]
        for value in values:
            digits = "".join(ch for ch in str(value or "") if ch.isdigit())
            if len(digits) >= 6:
                found[digits] = None
    return tuple(found)


async def code_lookups(client: TaricClient, state: DraftState, on: date) -> tuple[CodeLookup, ...]:
    async def one(code: str) -> CodeLookup | None:
        try:
            return await lookup_code(client, code, on)
        except (ProviderError, RecordingMissingError) as exc:
            logger.warning("TARIC lookup for %s on %s failed: %s", code, on, exc)
            return None

    answers = await asyncio.gather(*(one(code) for code in codes_on_lines(state)))
    return tuple(answer for answer in answers if answer is not None)


def currencies(state: DraftState) -> tuple[str, ...]:
    """The header currency, every invoice's own (a line is converted from its own invoice's
    currency) and every supporting document's."""
    invoice = state.draft.header.get("invoice_currency")
    found = [invoice.value if invoice is not None else None]
    found += [c.value for c in invoice.decision.candidates] if invoice is not None else []
    found += [d.currency for d in state.draft.supporting_documents]
    return tuple(sorted({c for c in found if isinstance(c, str) and c}))


async def exchange_rates(
    client: RatesClient, state: DraftState, on: date
) -> tuple[ExchangeRate, ...]:
    async def one(currency: str) -> ExchangeRate | None:
        try:
            return await client.customs_rate(currency, on)
        except (ProviderError, RecordingMissingError) as exc:
            logger.warning("ECB rate for %s on %s failed: %s", currency, on, exc)
            return None

    answers = await asyncio.gather(*(one(c) for c in currencies(state)))
    return tuple(answer for answer in answers if answer is not None)


class ReferenceInputs(BaseModel):
    """What the reference stage adds to the projection inputs (same field names)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    code_lookups: tuple[CodeLookup, ...]
    exchange_rates: tuple[ExchangeRate, ...]
    measures: tuple[MeasureSet, ...]
    supplementary_units: tuple[SupplementaryUnit, ...]
    measure_conditions: tuple[ConditionSet, ...]


async def reference_inputs(
    taric: TaricClient,
    rates: RatesClient,
    supplementary: SupplementaryClient,
    conditions: ConditionsClient,
    state: DraftState,
    on: date,
) -> ReferenceInputs:
    lookups, found = await asyncio.gather(
        code_lookups(taric, state, on), exchange_rates(rates, state, on)
    )
    keys = goods_keys(state, lookups)
    sets, units, conditioned = await asyncio.gather(
        measure_sets(taric, keys, on),
        supplementary_units(supplementary, tuple(dict.fromkeys(code for code, _ in keys)), on),
        condition_sets(conditions, keys, on),
    )
    return ReferenceInputs(
        code_lookups=lookups,
        exchange_rates=found,
        measures=sets,
        supplementary_units=units,
        measure_conditions=conditioned,
    )


async def supplementary_units(
    client: SupplementaryClient, codes: tuple[str, ...], on: date
) -> tuple[SupplementaryUnit, ...]:
    async def one(code: str) -> SupplementaryUnit | None:
        try:
            return await client.unit(code, on)
        except (ProviderError, RecordingMissingError) as exc:
            logger.warning("Supplementary unit for %s on %s failed: %s", code, on, exc)
            return None

    answers = await asyncio.gather(*(one(code) for code in codes))
    return tuple(answer for answer in answers if answer is not None)


def goods_keys(state: DraftState, lookups: tuple[CodeLookup, ...]) -> tuple[tuple[str, str], ...]:
    """(declarable code, origin) per line: the code TARIC completed, else the 10 digits given."""
    completed = {lookup.printed: lookup.code for lookup in lookups if lookup.code}
    found: dict[tuple[str, str], None] = {}
    for line in state.draft.lines:
        code_field, origin_field = line.fields.get("commodity_code"), line.fields.get("origin")
        digits = "".join(ch for ch in str(code_field.value if code_field else "") if ch.isdigit())
        code = completed.get(digits, digits)
        origin = origin_field.value if origin_field is not None else None
        if len(code) == 10 and isinstance(origin, str) and len(origin) == 2:
            found[(code, origin)] = None
    return tuple(found)


async def measure_sets(
    client: TaricClient, keys: tuple[tuple[str, str], ...], on: date
) -> tuple[MeasureSet, ...]:
    async def one(code: str, origin: str) -> MeasureSet | None:
        try:
            measures = await client.measures(code, origin, on)
        except (ProviderError, RecordingMissingError) as exc:
            logger.warning("TARIC measures for %s from %s on %s failed: %s", code, origin, on, exc)
            return None
        return MeasureSet(
            code=code, origin=origin, reference_date=on.isoformat(), measures=measures
        )

    answers = await asyncio.gather(*(one(code, origin) for code, origin in keys))
    return tuple(answer for answer in answers if answer is not None)


async def condition_sets(
    client: ConditionsClient, keys: tuple[tuple[str, str], ...], on: date
) -> tuple[ConditionSet, ...]:
    async def one(code: str, origin: str) -> ConditionSet | None:
        try:
            return await client.conditions(code, origin, on)
        except (ProviderError, RecordingMissingError) as exc:
            logger.warning("Conditions for %s from %s on %s failed: %s", code, origin, on, exc)
            return None

    answers = await asyncio.gather(*(one(code, origin) for code, origin in keys))
    return tuple(answer for answer in answers if answer is not None)
