"""The HS evaluation: the case file, sampling with record/replay, leakage exclusion, scoring."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

from docuai.core.recording import FileRecorder, RecordingMode
from docuai.draft.taric import GoodsCode
from docuai.hs.knowledge import KnowledgeSource, Passage
from docuai.llm.client import LlmClient
from docuai.llm.interface import LlmCompletion, LlmRequest, Usage
from tools.hs_eval import EVAL, ExcludingKnowledge, SampleRecorder, run_case
from tools.hs_eval_score import CaseResult, HsCase, SampleResult, load_cases, summarize

CASE = HsCase.model_validate(
    {"id": "perlite", "description": "Expanded perlite", "code": "6806209000",
     "date": "2026-10-01", "source": "test"}
)  # fmt: skip


def passage(reference: str, source: KnowledgeSource = "bti") -> Passage:
    return Passage(
        source=source, reference=reference, codes=("6806209000",), language="en",
        title=reference, text=reference,
    )  # fmt: skip


class Knowledge:
    def __init__(self) -> None:
        self.limits: list[int] = []

    async def search(
        self,
        query: str,
        *,
        sources: tuple[KnowledgeSource, ...],
        code_prefix: str = "",
        limit: int = 10,
    ) -> tuple[Passage, ...]:
        self.limits.append(limit)
        return tuple(passage(f"BTI {n}") for n in range(limit))

    async def notes_for(self, code: str) -> tuple[Passage, ...]:
        return (passage("Chapter 68 notes", "legal_note"), passage("BTI 0"))


class Declarable:
    async def under(self, code: str, on: date) -> tuple[GoodsCode, ...]:
        return (
            GoodsCode(code="6806209000", description="Other", declarable=True),
            GoodsCode(code="6806201000", description="Slag wool", declarable=True),
        )


class Scripted:
    name = "scripted"
    supported_params = frozenset({"max_output_tokens"})

    def __init__(self) -> None:
        self.calls = 0

    async def complete(self, request: LlmRequest) -> LlmCompletion:
        self.calls += 1
        if request.schema_name == "HsCandidates":
            answer: object = {"candidates": [{"code": "680620", "reasoning": "r", "sources": []}]}
        else:  # each call answers differently, so samples can disagree
            first = "6806209000" if self.calls % 4 == 2 else "6806201000"
            other = "6806201000" if first == "6806209000" else "6806209000"
            answer = {
                "ranked": [{"code": c, "reasoning": "r", "sources": []} for c in (first, other)]
            }
        return LlmCompletion(text=json.dumps(answer), usage=Usage(input_tokens=10))


def clients(provider: Scripted, root: Path, mode: RecordingMode, n: int) -> list[LlmClient]:
    return [LlmClient(provider, SampleRecorder(FileRecorder(root), i), mode) for i in range(n)]


async def test_samples_are_recorded_apart_and_replay_offline(tmp_path: Path) -> None:
    live = Scripted()
    knowledge = Knowledge()
    first = await run_case(
        CASE, knowledge=knowledge, declarable=Declarable(), model="m",
        clients=clients(live, tmp_path, RecordingMode.LIVE, 2),
    )  # fmt: skip
    assert live.calls == 4  # two model calls per sample: sample 1 is not sample 0's replay
    assert [s.top for s in first.samples] == ["6806209000", "6806201000"]
    assert first.agreement == Decimal("0.5")
    assert first.input_tokens == 40

    replay = Scripted()
    again = await run_case(
        CASE, knowledge=knowledge, declarable=Declarable(), model="m",
        clients=clients(replay, tmp_path, RecordingMode.REPLAY, 3),
    )  # fmt: skip
    assert replay.calls == 0
    assert again.samples[:2] == first.samples
    assert again.samples[2].missing  # sample 2 was never recorded


async def test_excluded_passages_are_never_shown(tmp_path: Path) -> None:
    inner = Knowledge()
    knowledge = ExcludingKnowledge(inner, ("BTI 0",))
    found = await knowledge.search("perlite", sources=("bti",), limit=3)
    assert [p.reference for p in found] == ["BTI 1", "BTI 2", "BTI 3"]
    assert inner.limits == [4]  # one more asked for, so the limit still holds
    assert [p.reference for p in await knowledge.notes_for("6806")] == ["Chapter 68 notes"]


def test_summary_counts_first_codes_and_top_three() -> None:
    def sample(n: int, *codes: str) -> SampleResult:
        return SampleResult(sample=n, codes=codes)

    results = [
        CaseResult(id="a", description="a", expected="6806209000", samples=(
            sample(0, "6806209000"), sample(1, "6806201000", "6806209000"),
        )),
        CaseResult(id="b", description="b", expected="3401201000", samples=(
            sample(0, "3401209000"), SampleResult(sample=1, error="down"),
        )),
    ]  # fmt: skip
    summary = summarize(results)
    assert summary.counts == {"exact10": 1, "prefix8": 1, "prefix6": 3, "top3": 2}
    assert summary.samples == 4
    assert summary.answered == 3
    assert summary.errors == 1
    assert summary.rates is not None
    assert summary.rates.top3 == Decimal("0.500")
    assert summary.mean_agreement == Decimal("0.500")
    assert summary.unanimous_cases == 0


def test_the_case_file_is_valid() -> None:
    cases = load_cases(EVAL / "cases.yaml").cases
    assert len(cases) >= 50
    assert len({c.code[:2] for c in cases}) >= 25  # many chapters, not one industry
