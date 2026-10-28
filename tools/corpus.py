"""Run the corpus through the production pipeline and score it (docs/test-packets.md).

    uv run poe corpus                  # development packets, replay mode (no network)
    uv run poe corpus --holdout        # holdout packets: only at the end of a milestone
    uv run poe corpus --synthetic      # synthetic packets (corpus/synthetic), scored on their own
    uv run poe corpus-record           # live: call providers, refresh recordings (needs keys)
    uv run poe corpus --save-baseline  # write corpus/baseline.json (scores only, committed)
    uv run poe corpus-record --extract openai:gpt-5.5 --tag gpt55   # model comparison
    uv run poe corpus-record --hs-off wco_note --tag no-wco         # HS without WCO notes
    uv run poe corpus-record --ocr anthropic:claude-sonnet-5-5 --tag ocr-sonnet  # page reader

Without those options the run scores the decided models (the Settings defaults), whatever
.env chooses for the app. A run with --ocr/--segment/--extract/--hs/--hs-off writes
report.<tag>.json and skips the baseline check: it compares models, it doesn't gate a change.

A scored packet whose field accuracy drops below corpus/baseline.json fails the run.
Expected values marked "draft" are not ground truth; the report says so.
"""

import argparse
import asyncio
import json
import sys
import tempfile
import time
from collections.abc import Iterable
from datetime import date
from decimal import Decimal
from pathlib import Path

from docuai.core.recording import FileRecorder, RecordingMode
from docuai.core.settings import Settings, get_settings
from docuai.jobs.pipeline import run_packet
from docuai.jobs.providers import build_deps
from docuai.llm.client import CallTrace
from tools.corpus_score import ExpectedPacket, ModelUsage, PacketScore, RunDocument, score
from tools.corpus_xml import xml_problems

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "corpus"


async def run_one(
    packet_dir: Path,
    settings: Settings,
    mode: RecordingMode,
    storage: Path,
    fresh: bool = False,
) -> PacketScore:
    expected = ExpectedPacket.model_validate_json(
        (packet_dir / "expected.json").read_text(encoding="utf-8")
    )
    files_dir = packet_dir / "files"
    base = PacketScore(
        packet=expected.packet,
        split=expected.split,
        expected_status=expected.status,
        status="no_files",
    )
    if not files_dir.is_dir():
        return base
    files = [(p.name, p.read_bytes()) for p in sorted(files_dir.iterdir()) if p.is_file()]
    # --fresh: an empty recorder, so every call is real and the time is drop-to-draft (§2).
    recordings = storage / "fresh" / packet_dir.name if fresh else packet_dir / "recordings"
    recorder = FileRecorder(recordings)
    deps = build_deps(settings, recorder=recorder, mode=mode, storage_root=storage)
    started = time.perf_counter()
    on = date.fromisoformat(expected.declaration_date) if expected.declaration_date else None
    run = await run_packet(files, deps, reference_date=on)
    seconds = Decimal(str(round(time.perf_counter() - started, 1)))
    usage = {
        "llm_calls": len(run.traces),
        "input_tokens": sum(t.usage.input_tokens for t in run.traces),
        "output_tokens": sum(t.usage.output_tokens for t in run.traces),
        "llm_latency_ms": sum(t.latency_ms for t in run.traces if not t.replayed),
        "seconds": seconds if fresh else None,
        "live_seconds": seconds if mode is RecordingMode.LIVE else None,
        "by_model": by_model(run.traces),
    }
    base = base.model_copy(update=usage)
    if run.missing_recordings:
        return base.model_copy(update={"status": "not_recorded", "problems": list(run.problems)})
    documents = [
        RunDocument(filename=d.filename, pages=d.pages, doc_type=d.info.doc_type)
        for d in run.documents
    ]
    result = score(expected, run.state, documents)
    result.problems = list(run.problems)
    result.xml_problems = xml_problems(run.state)
    return result.model_copy(update=usage)


def by_model(traces: Iterable[CallTrace]) -> dict[str, ModelUsage]:
    """Usage per "provider:model", for pricing a run (OCR page reads are not LLM traces)."""
    usage: dict[str, ModelUsage] = {}
    for t in traces:
        u = usage.setdefault(f"{t.provider}:{t.model}", ModelUsage())
        u.calls += 1
        u.input_tokens += t.usage.input_tokens
        u.output_tokens += t.usage.output_tokens
        if not t.replayed:
            u.live_calls += 1
            u.live_latency_ms += t.latency_ms
    return usage


async def run_corpus(
    corpus: Path,
    settings: Settings,
    *,
    holdout: bool,
    mode: RecordingMode,
    only: str | None = None,
    fresh: bool = False,
) -> list[PacketScore]:
    split = "holdout" if holdout else "development"
    results = []
    with tempfile.TemporaryDirectory() as storage:
        for packet_dir in sorted(p for p in (corpus / "packets").iterdir() if p.is_dir()):
            if only and packet_dir.name != only:
                continue
            raw = json.loads((packet_dir / "expected.json").read_text(encoding="utf-8"))
            if raw.get("split") != split:
                continue
            results.append(await run_one(packet_dir, settings, mode, Path(storage), fresh))
    return results


def report(results: list[PacketScore], settings: Settings) -> dict[str, object]:
    scored = [r for r in results if r.status == "scored"]
    correct = sum(r.field_correct for r in scored)
    total = sum(r.field_total for r in scored)
    doc_correct = sum(r.document_correct for r in scored)
    doc_total = sum(r.document_total for r in scored)
    return {
        "note": "Scored against expected.json files; 'draft' expectations are not ground truth.",
        "models": {
            "ocr": settings.ocr_model,
            "segment": settings.segment_model,
            "extract": settings.extract_model,
            "services": settings.services_model,
            "hs": settings.hs_model,
            "hs_sources_off": sorted(settings.hs_sources_off),
        },
        "field_accuracy": str((Decimal(correct) / total).quantize(Decimal("0.001")))
        if total
        else None,
        "fields": {"correct": correct, "total": total},
        "document_type_accuracy": (
            str((Decimal(doc_correct) / doc_total).quantize(Decimal("0.001")))
            if doc_total
            else None
        ),
        "documents": {"correct": doc_correct, "total": doc_total},
        "boundaries": _boundaries(scored),
        "findings": _findings(scored),
        "xml_ready": {
            "ready": sum(1 for r in scored if r.xml_problems == []),
            "scored": len(scored),
        },
        "llm": {
            "calls": sum(r.llm_calls for r in results),
            "input_tokens": sum(r.input_tokens for r in results),
            "output_tokens": sum(r.output_tokens for r in results),
            "latency_ms": sum(r.llm_latency_ms for r in results),
            "by_model": _total_by_model(results),
        },
        "packets": [
            r.model_dump(mode="json")
            | {"field_accuracy": str(r.field_accuracy) if r.field_accuracy is not None else None}
            for r in results
        ],
    }


def _total_by_model(results: list[PacketScore]) -> dict[str, object]:
    total: dict[str, ModelUsage] = {}
    for r in results:
        for name, u in r.by_model.items():
            t = total.setdefault(name, ModelUsage())
            t.calls += u.calls
            t.input_tokens += u.input_tokens
            t.output_tokens += u.output_tokens
            t.live_calls += u.live_calls
            t.live_latency_ms += u.live_latency_ms
    return {name: u.model_dump() for name, u in sorted(total.items())}


def _boundaries(scored: list[PacketScore]) -> dict[str, object]:
    """Where documents start inside files: precision, recall and files split exactly right."""
    found = sum(r.boundaries_found for r in scored)
    extra = sum(r.boundaries_extra for r in scored)
    missed = sum(r.boundaries_missed for r in scored)
    right = sum(r.files_split_right for r in scored)
    files = sum(r.files_total for r in scored)
    return {
        "precision": str(_ratio(found, found + extra)) if found + extra else None,
        "recall": str(_ratio(found, found + missed)) if found + missed else None,
        "found": found,
        "extra": extra,
        "missed": missed,
        "files_split_right": right,
        "files": files,
    }


def _ratio(part: int, whole: int) -> Decimal:
    return (Decimal(part) / whole).quantize(Decimal("0.001"))


def _findings(scored: list[PacketScore]) -> dict[str, object]:
    """Recall of expected findings and precision (raised findings that aren't forbidden)."""
    expected = sum(r.findings_expected for r in scored)
    raised = sum(r.findings_raised for r in scored)
    found = sum(r.findings_expected_raised for r in scored)
    forbidden = sum(r.findings_forbidden_raised for r in scored)
    return {
        "recall": str((Decimal(found) / expected).quantize(Decimal("0.001"))) if expected else None,
        "precision": (
            str((1 - Decimal(forbidden) / raised).quantize(Decimal("0.001"))) if raised else None
        ),
        "raised": raised,
        "forbidden_raised": forbidden,
        "expected": expected,
    }


def regressions(results: list[PacketScore], baseline: dict[str, str]) -> list[str]:
    found = []
    for r in results:
        before = baseline.get(r.packet)
        if (
            before is not None
            and r.field_accuracy is not None
            and r.field_accuracy < Decimal(before)
        ):
            found.append(f"{r.packet}: field accuracy {r.field_accuracy} < baseline {before}")
    return found


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="corpus")
    parser.add_argument("--holdout", action="store_true", help="score the holdout packets")
    parser.add_argument("--synthetic", action="store_true", help="score the synthetic packets")
    parser.add_argument("--live", action="store_true", help="call providers and record responses")
    parser.add_argument("--packet", help="run one packet by id")
    parser.add_argument("--save-baseline", action="store_true", help="write corpus/baseline.json")
    parser.add_argument("--segment", help="segment role as provider:model")
    parser.add_argument("--extract", help="extract role as provider:model")
    parser.add_argument("--services", help="services role (service invoices) as provider:model")
    parser.add_argument("--hs", help="HS suggester as provider:model")
    parser.add_argument("--hs-off", nargs="+", help="knowledge sources the HS suggester skips")
    parser.add_argument("--tag", help="report name for a model comparison run")
    parser.add_argument("--ocr", help="page reader (OCR) role as provider:model")
    parser.add_argument(
        "--fresh", action="store_true", help="time real calls (no recordings): drop-to-draft"
    )
    args = parser.parse_args(argv)
    mode = RecordingMode.LIVE if args.live or args.fresh else RecordingMode.REPLAY
    off = frozenset(args.hs_off or ())
    overrides = {
        "ocr_model": args.ocr,
        "segment_model": args.segment,
        "extract_model": args.extract,
        "services_model": args.services,
        "hs_model": args.hs,
    }
    comparing = any(overrides.values()) or bool(off) or args.tag is not None or args.fresh
    decided = {name: Settings.model_fields[name].default for name in overrides}
    chosen = decided | {name: value for name, value in overrides.items() if value}
    settings = get_settings().model_copy(update={**chosen, "hs_sources_off": off})
    root = CORPUS / "synthetic" if args.synthetic else CORPUS
    results = asyncio.run(
        run_corpus(
            root,
            settings,
            holdout=args.holdout,
            mode=mode,
            only=args.packet,
            fresh=args.fresh,
        )
    )

    name = "report.holdout.json" if args.holdout else "report.json"
    if comparing:
        tag = args.tag or ("timing" if args.fresh else "compare")
        name = f"report.{tag}{'.holdout' if args.holdout else ''}.json"
    summary = report(results, settings)
    (root / name).write_text(json.dumps(summary, indent=2, ensure_ascii=False), "utf-8")
    for r in results:
        accuracy = r.field_accuracy if r.field_accuracy is not None else "-"
        docs = f"{r.document_correct}/{r.document_total}"
        timing = f"  {r.seconds}s" if r.seconds is not None else ""
        status = f"({r.expected_status}){timing}"
        xml = (
            "-" if r.xml_problems is None else ("ok" if not r.xml_problems else len(r.xml_problems))
        )
        print(
            f"{r.packet:40} {r.status:13} fields {accuracy}  docs {docs:6} xml {xml!s:3} {status}"
        )
    where = f"{root.relative_to(ROOT)}/{name}"
    print(f"field accuracy (scored packets): {summary['field_accuracy']}  -> {where}")
    print(f"document type accuracy: {summary['document_type_accuracy']}")
    print(f"boundaries: {summary['boundaries']}")
    print(f"findings: {summary['findings']}")
    hs = [r.hs for r in results]
    total = sum(h.total for h in hs)
    exact, prefix8, prefix6 = (sum(h.exact10 for h in hs), sum(h.prefix8 for h in hs),
                               sum(h.prefix6 for h in hs))  # fmt: skip
    print(f"commodity codes: exact {exact}/{total}, 8 digits {prefix8}, 6 digits {prefix6}")
    print(f"llm: {summary['llm']}")
    ready = summary["xml_ready"]
    assert isinstance(ready, dict)
    print(f"BG415A complete and valid: {ready['ready']}/{ready['scored']} packets")
    for r in results:
        for problem in r.xml_problems or []:
            print(f"  {r.packet}: {problem}")
    if comparing:
        return 0

    baseline_path = root / "baseline.json"
    scores = {r.packet: str(r.field_accuracy) for r in results if r.field_accuracy is not None}
    if args.save_baseline:
        baseline_path.write_text(json.dumps(scores, indent=2, sort_keys=True) + "\n", "utf-8")
        print("baseline saved")
        return 0
    baseline = json.loads(baseline_path.read_text("utf-8")) if baseline_path.is_file() else {}
    dropped = regressions(results, baseline)
    for line in dropped:
        print(f"REGRESSION {line}")
    return 1 if dropped else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
