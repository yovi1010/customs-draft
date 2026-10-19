"""The hs_suggest stage (ARCHITECTURE.md §8, §10.1): which lines get suggestions, and the wiring.

A line is classified when it has no commodity code, or TARIC doesn't know its code or it
isn't declarable (HS-01). A code with several completions (HS-02) already offers its
candidates. Declarable codes come from the TARIC web service (reference/completion.py),
the knowledge from hs_passages (jobs/hs_knowledge.py). A suggestion that can't be made
(provider down, no recording) is left out; the line keeps its gap.
"""

import logging
from datetime import date

from docuai.core.recording import RecordingMissingError
from docuai.core.retry import ProviderError
from docuai.draft.hs import HsSuggestion
from docuai.draft.model import DraftState
from docuai.draft.taric import CodeLookup, GoodsCode
from docuai.hs.knowledge import KnowledgeSearch
from docuai.hs.suggest import GoodsToClassify, suggest_codes
from docuai.llm.client import CallTrace, LlmClient
from docuai.llm.interface import StructuredOutputError
from docuai.reference.completion import heading_codes, lookup_code
from docuai.reference.taric import TaricClient

logger = logging.getLogger(__name__)
UNKNOWN = ("invalid", "not_found")


class TaricDeclarable:
    """``DeclarableCodes`` (hs/suggest.py) from the TARIC web service."""

    def __init__(self, client: TaricClient) -> None:
        self._client = client

    async def under(self, code: str, on: date) -> tuple[GoodsCode, ...]:
        if len(code) == 4:
            return await heading_codes(self._client, code, on)
        lookup = await lookup_code(self._client, code, on)
        if lookup.candidates:
            return tuple(c for c in lookup.candidates if c.declarable)
        if lookup.code is None:
            return ()
        described = await self._client.describe(lookup.code, on)
        return (described,) if described is not None and described.declarable else ()


def goods_to_classify(
    state: DraftState, lookups: tuple[CodeLookup, ...]
) -> tuple[GoodsToClassify, ...]:
    status = {lookup.printed: lookup.status for lookup in lookups}
    found = []
    for line in state.draft.lines:
        code_field = line.fields.get("commodity_code")
        description = line.fields.get("description")
        origin = line.fields.get("origin")
        code = "".join(ch for ch in str(code_field.value if code_field else "") if ch.isdigit())
        if description is None or not isinstance(description.value, str):
            continue
        if code and status.get(code) not in UNKNOWN:
            continue
        found.append(
            GoodsToClassify(
                line_key=line.line_key,
                description=description.value,
                origin=origin.value
                if origin is not None and isinstance(origin.value, str)
                else None,
            )
        )
    return tuple(found)


async def hs_suggestions(
    goods: tuple[GoodsToClassify, ...],
    *,
    knowledge: KnowledgeSearch,
    taric: TaricClient,
    client: LlmClient,
    model: str,
    on: date,
) -> tuple[tuple[HsSuggestion, ...], tuple[CallTrace, ...]]:
    suggestions: list[HsSuggestion] = []
    traces: list[CallTrace] = []
    declarable = TaricDeclarable(taric)
    for item in goods:  # one line at a time: the calls of a line depend on each other
        try:
            suggestion, calls = await suggest_codes(
                item, knowledge=knowledge, declarable=declarable, client=client, model=model, on=on
            )
        except (ProviderError, RecordingMissingError, StructuredOutputError) as exc:
            logger.warning("HS suggestion for line %s failed: %s", item.line_key, exc)
            continue
        suggestions.append(suggestion)
        traces += calls
    return tuple(suggestions), tuple(traces)
