"""Project a packet with its reference data and HS suggestions (ARCHITECTURE.md §7, §8).

One path for the worker and the packet view: project the facts, look up what TARIC and
the rates services say about them, ask the HS suggester about lines without a valid
code, then look up the suggested codes too. Every outside answer comes through the
call cache, so the view (which only replays) gets what the worker computed.
"""

from dataclasses import dataclass
from datetime import date

from docuai.draft.model import DraftState
from docuai.hs.knowledge import KnowledgeSearch
from docuai.jobs.hs_stage import goods_to_classify, hs_suggestions
from docuai.jobs.reference import reference_inputs
from docuai.llm.client import CallTrace, LlmClient
from docuai.projection.project import ProjectionInputs, project
from docuai.reference.conditions import ConditionsClient
from docuai.reference.rates import RatesClient
from docuai.reference.supplementary import SupplementaryClient
from docuai.reference.taric import TaricClient


@dataclass(frozen=True)
class ReferenceServices:
    taric: TaricClient
    rates: RatesClient
    supplementary: SupplementaryClient
    conditions: ConditionsClient


@dataclass(frozen=True)
class HsServices:
    client: LlmClient
    model: str
    knowledge: KnowledgeSearch


async def enriched_state(
    inputs: ProjectionInputs, reference: ReferenceServices, hs: HsServices, on: date
) -> tuple[DraftState, tuple[CallTrace, ...]]:
    """The projected draft, and the HS suggester's calls (for the trace)."""
    inputs = await _with_reference(inputs, reference, on)
    state = project(inputs)
    goods = goods_to_classify(state, inputs.code_lookups)
    if not goods:
        return state, ()
    suggestions, traces = await hs_suggestions(
        goods,
        knowledge=hs.knowledge,
        taric=reference.taric,
        client=hs.client,
        model=hs.model,
        on=on,
    )
    if not suggestions:
        return state, traces
    inputs = await _with_reference(
        inputs.model_copy(update={"hs_suggestions": suggestions}), reference, on
    )
    return project(inputs), traces


async def _with_reference(
    inputs: ProjectionInputs, reference: ReferenceServices, on: date
) -> ProjectionInputs:
    added = await reference_inputs(
        reference.taric,
        reference.rates,
        reference.supplementary,
        reference.conditions,
        project(inputs),
        on,
    )
    return inputs.model_copy(update=dict(added))
