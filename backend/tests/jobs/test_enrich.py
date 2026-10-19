"""Reference data, then HS suggestions: a line without a code gets the suggested one."""

import json
from datetime import date
from pathlib import Path

from builders import doc, obs

from docuai.checks.catalogue import load_tolerances
from docuai.core.recording import FileRecorder, RecordingMode
from docuai.draft.precedence import load_precedence
from docuai.hs.knowledge import KnowledgeSource, Passage
from docuai.jobs.enrich import HsServices, ReferenceServices, enriched_state
from docuai.llm.client import LlmClient
from docuai.llm.interface import LlmCompletion, LlmRequest, Usage
from docuai.projection.project import ProjectionInputs
from docuai.reference.conditions import ConditionsClient
from docuai.reference.rates import RatesClient
from docuai.reference.supplementary import SupplementaryClient
from docuai.reference.taric import TaricClient

RECORDINGS = Path(__file__).parents[1] / "reference" / "recordings"
ON = date(2026, 9, 15)


class Knowledge:
    async def search(
        self,
        query: str,
        *,
        sources: tuple[KnowledgeSource, ...],
        code_prefix: str = "",
        limit: int = 10,
    ) -> tuple[Passage, ...]:
        return (
            Passage(
                source="bti", reference="BTI A", codes=("3904100080",), language="en",
                title="PVC", text="polyvinyl chloride",
            ),
        )  # fmt: skip

    async def notes_for(self, code: str) -> tuple[Passage, ...]:
        return ()


class Scripted:
    name = "scripted"
    supported_params = frozenset({"max_output_tokens"})

    async def complete(self, request: LlmRequest) -> LlmCompletion:
        if request.schema_name == "HsCandidates":
            answer: object = {
                "candidates": [{"code": "390410", "reasoning": "PVC", "sources": ["P1"]}]
            }
        else:
            answer = {
                "ranked": [{"code": "3904100080", "reasoning": "PVC resin", "sources": ["P1"]}]
            }
        return LlmCompletion(text=json.dumps(answer), usage=Usage())


async def test_a_line_without_a_code_takes_the_first_suggestion(tmp_path: Path) -> None:
    replay = FileRecorder(RECORDINGS)
    inputs = ProjectionInputs(
        documents=(doc("inv", "commercial_invoice"),),
        observations=(obs("inv", "row.description", "PVC resin", row_number=1),),
        commands=(),
        precedence=load_precedence(),
        tolerances=load_tolerances(),
    )
    state, traces = await enriched_state(
        inputs,
        ReferenceServices(
            taric=TaricClient(recorder=replay, mode=RecordingMode.REPLAY),
            rates=RatesClient(recorder=replay, mode=RecordingMode.REPLAY),
            supplementary=SupplementaryClient(recorder=replay, mode=RecordingMode.REPLAY),
            conditions=ConditionsClient(recorder=replay, mode=RecordingMode.REPLAY),
        ),
        HsServices(
            client=LlmClient(Scripted(), FileRecorder(tmp_path), RecordingMode.LIVE),
            model="m",
            knowledge=Knowledge(),
        ),
        ON,
    )
    (line,) = state.draft.lines
    assert line.fields["commodity_code"].value == "3904100080"
    assert [s.line_key for s in state.draft.hs_suggestions] == [line.line_key]
    assert len(traces) == 2  # candidates, then the choice
