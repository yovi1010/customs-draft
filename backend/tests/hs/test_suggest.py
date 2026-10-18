"""HS suggestions with scripted model answers: code keeps only offered codes and real citations."""

import json
from datetime import date
from pathlib import Path

from docuai.core.recording import FileRecorder, RecordingMode
from docuai.draft.hs import HsSuggestion
from docuai.draft.taric import GoodsCode
from docuai.hs.knowledge import KnowledgeSource, Passage
from docuai.hs.suggest import GoodsToClassify, suggest_codes
from docuai.llm.client import LlmClient
from docuai.llm.interface import LlmCompletion, LlmRequest, TextPart, Usage

ON = date(2026, 10, 15)
GOODS = GoodsToClassify(line_key="L1", description="Expanded perlite filter aid, 20 kg bags")


def passage(source: KnowledgeSource, reference: str, code: str) -> Passage:
    return Passage(
        source=source, reference=reference, codes=(code,), language="en", title=reference,
        text=f"text of {reference}",
    )  # fmt: skip


class Knowledge:
    async def search(
        self,
        query: str,
        *,
        sources: tuple[KnowledgeSource, ...],
        code_prefix: str = "",
        limit: int = 10,
    ) -> tuple[Passage, ...]:
        if sources == ("bti",):
            return (
                passage("bti", "BTI A", "6806209000"),
                passage("bti", "BTI B", "6806209000"),
                passage("bti", "BTI C", "3802900090"),
            )
        return (passage("wco_note", "WCO EN 68.06", "6806"),)

    async def notes_for(self, code: str) -> tuple[Passage, ...]:
        return (passage("legal_note", "Chapter 68 notes", "68"),)


class Declarable:
    async def under(self, code: str, on: date) -> tuple[GoodsCode, ...]:
        offered = {
            "680620": (GoodsCode(code="6806209000", description="Other", declarable=True),),
            "38029000": (GoodsCode(code="3802900090", description="Other", declarable=True),),
        }
        return offered.get(code, ())


class Scripted:
    name = "scripted"
    supported_params = frozenset({"max_output_tokens", "temperature"})

    def __init__(self, choose: list[dict[str, object]]) -> None:
        self.choose = choose
        self.requests: list[LlmRequest] = []

    async def complete(self, request: LlmRequest) -> LlmCompletion:
        self.requests.append(request)
        if request.schema_name == "HsCandidates":
            answer: object = {
                "candidates": [
                    {"code": "680620", "reasoning": "expanded perlite", "sources": ["P1"]},
                    {"code": "38029000", "reasoning": "filter aid", "sources": ["P4"]},
                    {"code": "68", "reasoning": "too short: dropped", "sources": []},
                ]
            }
        else:
            answer = {"ranked": self.choose}
        return LlmCompletion(text=json.dumps(answer), usage=Usage())


async def run(choose: list[dict[str, object]], tmp_path: Path) -> tuple[HsSuggestion, Scripted]:
    provider = Scripted(choose)
    client = LlmClient(provider, FileRecorder(tmp_path), RecordingMode.LIVE)
    suggestion, traces = await suggest_codes(
        GOODS, knowledge=Knowledge(), declarable=Declarable(), client=client, model="m", on=ON
    )
    assert len(traces) == 2
    return suggestion, provider


async def test_codes_are_ranked_cited_and_supported_by_rulings(tmp_path: Path) -> None:
    choose: list[dict[str, object]] = [
        {"code": "6806209000", "reasoning": "perlite, expanded", "sources": ["P1", "P2", "P9"]},
        {"code": "3802900090", "reasoning": "if treated as activated", "sources": ["P4"]},
    ]
    suggestion, provider = await run(choose, tmp_path)
    first, second = suggestion.codes
    assert (first.code, first.support, second.code, second.support) == (
        "6806209000", 2, "3802900090", 1,
    )  # fmt: skip
    assert first.sources == ("Chapter 68 notes", "BTI A")  # P9 was never shown: dropped
    shown = provider.requests[1].user[0]
    assert isinstance(shown, TextPart)
    assert "6806209000 Other" in shown.text
    assert "3802900090 Other" in shown.text


async def test_a_code_taric_did_not_offer_is_dropped(tmp_path: Path) -> None:
    choose: list[dict[str, object]] = [
        {"code": "6806100000", "reasoning": "invented", "sources": []},
        {"code": "6806209000", "reasoning": "offered", "sources": []},
    ]
    suggestion, _ = await run(choose, tmp_path)
    assert [c.code for c in suggestion.codes] == ["6806209000"]
