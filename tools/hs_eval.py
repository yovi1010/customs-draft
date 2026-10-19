"""Run the HS suggester on the evaluation set and score it (corpus/hs_eval/cases.yaml).

    uv run poe hs-eval                              # replay (no network), words + meaning
    uv run poe hs-eval --retriever words            # knowledge search by words only
    uv run poe hs-eval --hs-off wco_note            # without the WCO explanatory notes
    uv run poe hs-eval --live --samples 3           # call providers, record the answers
    uv run poe hs-eval --hs anthropic:claude-haiku-5-5 --case laptop

The suggester is the production one (hs/suggest.py) with the production knowledge store
and TARIC lookups, all through record/replay into corpus/hs_eval/recordings. Each case is
run --samples times: sample n records its model calls under a key that includes n (sample
0 is the plain call), while knowledge and TARIC lookups are shared by all samples, so the
samples differ only by the model's answers. A case's ``exclude`` references are never
shown to the model. Writes corpus/hs_eval/report.<tag>.json.
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

from pydantic import JsonValue

from docuai.core.recording import (
    CallRecord,
    FileRecorder,
    Recorder,
    RecordingMissingError,
    RecordingMode,
    call_key,
)
from docuai.core.retry import ProviderError
from docuai.core.settings import Settings, get_settings
from docuai.db.engine import get_sessionmaker
from docuai.hs.knowledge import KnowledgeSearch, KnowledgeSource, Passage
from docuai.hs.recorded import RecordedKnowledge
from docuai.hs.suggest import DeclarableCodes, GoodsToClassify, suggest_codes
from docuai.jobs.hs_knowledge import PostgresKnowledge
from docuai.jobs.hs_stage import TaricDeclarable
from docuai.jobs.providers import llm_role
from docuai.llm.client import LlmClient
from docuai.llm.embeddings import LocalEmbedder
from docuai.llm.interface import StructuredOutputError
from docuai.reference.taric import TaricClient
from tools.hs_eval_score import CaseResult, HsCase, SampleResult, case_line, load_cases, summarize

ROOT = Path(__file__).resolve().parent.parent
EVAL = ROOT / "corpus" / "hs_eval"
RETRIEVERS = ("words", "meaning")


class SampleRecorder:
    """Sample n of a case: its model calls get their own recordings, other calls are shared."""

    def __init__(self, inner: Recorder, sample: int) -> None:
        self._inner = inner
        self._sample = sample

    def _key(self, kind: str, key: str) -> str:
        if kind != "llm" or self._sample == 0:
            return key
        return call_key({"key": key, "sample": self._sample})

    async def get(self, kind: str, key: str) -> CallRecord | None:
        return await self._inner.get(kind, self._key(kind, key))

    async def put(self, record: CallRecord) -> None:
        sampled = self._key(record.kind, record.key)
        await self._inner.put(record.model_copy(update={"key": sampled}))


class ExcludingKnowledge:
    """The knowledge store without some passages (a case taken from a ruling: no leakage)."""

    def __init__(self, inner: KnowledgeSearch, exclude: tuple[str, ...]) -> None:
        self._inner = inner
        self._exclude = frozenset(exclude)

    async def search(
        self,
        query: str,
        *,
        sources: tuple[KnowledgeSource, ...],
        code_prefix: str = "",
        limit: int = 10,
    ) -> tuple[Passage, ...]:
        found = await self._inner.search(
            query, sources=sources, code_prefix=code_prefix, limit=limit + len(self._exclude)
        )
        return self._kept(found)[:limit]

    async def notes_for(self, code: str) -> tuple[Passage, ...]:
        return self._kept(await self._inner.notes_for(code))

    def _kept(self, found: tuple[Passage, ...]) -> tuple[Passage, ...]:
        return tuple(p for p in found if p.reference not in self._exclude)


async def run_case(
    case: HsCase,
    *,
    knowledge: KnowledgeSearch,
    declarable: DeclarableCodes,
    clients: list[LlmClient],
    model: str,
) -> CaseResult:
    """Every sample of one case, one after the other (they share the lookups)."""
    goods = GoodsToClassify(line_key=case.id, description=case.description, origin=case.origin)
    search = ExcludingKnowledge(knowledge, case.exclude) if case.exclude else knowledge
    samples: list[SampleResult] = []
    tokens_in = tokens_out = 0
    for index, client in enumerate(clients):
        try:
            suggestion, traces = await suggest_codes(
                goods, knowledge=search, declarable=declarable, client=client, model=model,
                on=case.on,
            )  # fmt: skip
        except RecordingMissingError as exc:
            samples.append(SampleResult(sample=index, error=str(exc), missing=True))
            continue
        except (ProviderError, StructuredOutputError) as exc:
            samples.append(SampleResult(sample=index, error=str(exc)))
            continue
        tokens_in += sum(t.usage.input_tokens for t in traces)
        tokens_out += sum(t.usage.output_tokens for t in traces)
        samples.append(SampleResult(sample=index, codes=tuple(c.code for c in suggestion.codes)))
    return CaseResult(
        id=case.id,
        description=case.description,
        expected=case.code,
        samples=tuple(samples),
        input_tokens=tokens_in,
        output_tokens=tokens_out,
    )


async def run_eval(
    cases: tuple[HsCase, ...],
    settings: Settings,
    *,
    retriever: str,
    samples: int,
    mode: RecordingMode,
    recordings: Path,
    jobs: int,
) -> list[CaseResult]:
    recorder = FileRecorder(recordings)
    embedder = LocalEmbedder(settings.hs_embedding_model) if retriever == "meaning" else None
    store = PostgresKnowledge(get_sessionmaker(), embedder)  # opened only by a live lookup
    knowledge = RecordedKnowledge(
        store, recorder, mode, settings.hs_sources_off, retriever=store.retriever
    )
    declarable = TaricDeclarable(TaricClient(recorder=recorder, mode=mode))
    clients = [
        llm_role(settings, settings.hs_model, SampleRecorder(recorder, n), mode).client
        for n in range(samples)
    ]
    model = settings.hs_model.partition(":")[2]
    gate = asyncio.Semaphore(jobs)

    async def one(case: HsCase) -> CaseResult:
        async with gate:
            result = await run_case(
                case, knowledge=knowledge, declarable=declarable, clients=clients, model=model
            )
            print(case_line(result), flush=True)
            return result

    return list(await asyncio.gather(*(one(case) for case in cases)))


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="hs-eval")
    parser.add_argument("--live", action="store_true", help="call providers and record answers")
    parser.add_argument("--hs", help="HS suggester as provider:model (default: the decided one)")
    parser.add_argument("--hs-off", nargs="+", default=[], help="knowledge sources to skip")
    parser.add_argument(
        "--retriever", choices=RETRIEVERS, default="meaning", help="words, or words + meaning"
    )
    parser.add_argument("--samples", type=int, default=3, help="runs per case")
    parser.add_argument("--case", nargs="+", help="only these case ids")
    parser.add_argument("--jobs", type=int, default=4, help="cases run at the same time")
    parser.add_argument("--tag", help="report name (default: from the options)")
    parser.add_argument("--cases", type=Path, default=EVAL / "cases.yaml")
    parser.add_argument("--recordings", type=Path, default=EVAL / "recordings")
    args = parser.parse_args(argv)
    if args.samples < 1 or args.jobs < 1:
        parser.error("--samples and --jobs must be at least 1")
    mode = RecordingMode.LIVE if args.live else RecordingMode.REPLAY
    hs_model = args.hs or Settings.model_fields["hs_model"].default
    off = frozenset(args.hs_off)
    settings = get_settings().model_copy(update={"hs_model": hs_model, "hs_sources_off": off})
    case_file = load_cases(args.cases)
    cases = tuple(c for c in case_file.cases if not args.case or c.id in args.case)
    if args.case and len(cases) != len(set(args.case)):
        parser.error(f"unknown case ids: {sorted(set(args.case) - {c.id for c in cases})}")

    print(f"{'case':28} {'expected':10}  first code per sample (= exact, 3 top 3, 8, 6, x, ?)")
    results = asyncio.run(
        run_eval(cases, settings, retriever=args.retriever, samples=args.samples, mode=mode,
                 recordings=args.recordings, jobs=args.jobs)
    )  # fmt: skip
    summary = summarize(results)
    tag = args.tag or "-".join(
        [hs_model.replace(":", "_"), args.retriever, *(f"no-{s}" for s in sorted(off))]
    )
    config: dict[str, JsonValue] = {
        "cases_version": case_file.version, "hs_model": hs_model, "retriever": args.retriever,
        "hs_sources_off": sorted(off), "samples": args.samples,
    }  # fmt: skip
    report = {
        "config": config,
        "summary": summary.model_dump(mode="json"),
        "cases": [r.model_dump(mode="json") | {"agreement": str(r.agreement)} for r in results],
    }
    path = args.cases.parent / f"report.{tag}.json"
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    counts = summary.counts
    n = summary.samples
    print(f"config: {json.dumps(config)}")
    print(
        f"samples {n} ({summary.cases} cases), answered {summary.answered}, "
        f"errors {summary.errors}, not recorded {summary.missing}"
    )
    print(
        f"exact 10: {counts['exact10']}/{n}  8 digits: {counts['prefix8']}/{n}  "
        f"6 digits: {counts['prefix6']}/{n}  top 3: {counts['top3']}/{n}"
    )
    print(
        f"agreement: mean {summary.mean_agreement}, unanimous {summary.unanimous_cases}/"
        f"{summary.cases}; tokens {summary.input_tokens} in / {summary.output_tokens} out"
    )
    print(f"-> {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}")
    return 1 if summary.missing and mode is RecordingMode.REPLAY else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
