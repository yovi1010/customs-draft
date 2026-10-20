"""HS suggestions with scripted model answers: code keeps only offered codes and real citations."""

import json
from datetime import date
from pathlib import Path

from docuai.core.recording import FileRecorder, RecordingMode
from docuai.draft.hs import HsSuggestion
from docuai.draft.taric import GoodsCode
from docuai.hs.knowledge import KnowledgeSource, Passage
from docuai.hs.suggest import MAX_OFFERED, GoodsToClassify, suggest_codes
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
            "8471": tuple(
                GoodsCode(code=f"84710{n:03}00", description="Other", declarable=True)
                for n in range(1, 100)
            ),
        }
        return offered.get(code, ())


CANDIDATES: list[dict[str, object]] = [
    {"code": "680620", "reasoning": "expanded perlite", "sources": ["P1"]},
    {"code": "38029000", "reasoning": "filter aid", "sources": ["P4"]},
    {"code": "68", "reasoning": "too short: dropped", "sources": []},
]


class Scripted:
    name = "scripted"
    supported_params = frozenset({"max_output_tokens", "temperature"})

    def __init__(
        self, choose: list[dict[str, object]], candidates: list[dict[str, object]] = CANDIDATES
    ) -> None:
        self.choose = choose
        self.candidates = candidates
        self.requests: list[LlmRequest] = []

    async def complete(self, request: LlmRequest) -> LlmCompletion:
        self.requests.append(request)
        if request.schema_name == "HsCandidates":
            answer: object = {"candidates": self.candidates}
        else:
            answer = {"ranked": self.choose}
        return LlmCompletion(text=json.dumps(answer), usage=Usage())


async def run(
    choose: list[dict[str, object]],
    tmp_path: Path,
    candidates: list[dict[str, object]] = CANDIDATES,
) -> tuple[HsSuggestion, Scripted]:
    provider = Scripted(choose, candidates)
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


def codes_shown(provider: Scripted) -> list[str]:
    shown = provider.requests[1].user[0]
    assert isinstance(shown, TextPart)
    return shown.text.split("BEGIN_CODES\n")[1].split("\nEND_CODES")[0].splitlines()


async def test_a_candidate_without_declarable_codes_is_widened_up_the_hierarchy(
    tmp_path: Path,
) -> None:
    candidates: list[dict[str, object]] = [
        {"code": "68062010", "reasoning": "a CN code that no longer exists", "sources": []},
        {"code": "3802900090", "reasoning": "10 digits: read as its CN code", "sources": []},
    ]
    choose: list[dict[str, object]] = [{"code": "6806209000", "reasoning": "", "sources": []}]
    suggestion, provider = await run(choose, tmp_path, candidates)
    assert [c.code for c in suggestion.codes] == ["6806209000"]
    assert codes_shown(provider) == [
        "68062010: no declarable code on 2026-10-15; the codes under 680620 instead:",
        "6806209000 Other",
        "3802900090 Other",
    ]


async def test_a_line_offers_a_bounded_number_of_codes(tmp_path: Path) -> None:
    candidates: list[dict[str, object]] = [
        {"code": "84716010", "reasoning": "widened to the heading", "sources": []},
    ]
    suggestion, provider = await run([], tmp_path, candidates)
    codes = codes_shown(provider)
    assert len(codes) == 1 + MAX_OFFERED
    assert codes[:2] == [
        "84716010: no declarable code on 2026-10-15; the codes under 8471 instead:",
        "8471000100 Other",
    ]
    assert suggestion.codes == ()


async def test_a_printed_code_with_several_completions_has_them_ranked_only(
    tmp_path: Path,
) -> None:
    goods = GOODS.model_copy(update={"printed": "38029000"})
    choose: list[dict[str, object]] = [{"code": "3802900090", "reasoning": "", "sources": []}]
    provider = Scripted(choose)
    client = LlmClient(provider, FileRecorder(tmp_path), RecordingMode.LIVE)
    suggestion, traces = await suggest_codes(
        goods, knowledge=Knowledge(), declarable=Declarable(), client=client, model="m", on=ON
    )
    assert len(traces) == 1  # no candidates step: the printed code is the candidate
    assert [r.schema_name for r in provider.requests] == ["HsChoice"]
    assert [c.code for c in suggestion.codes] == ["3802900090"]
