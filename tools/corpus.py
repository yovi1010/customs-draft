"""Run the corpus through the production pipeline and score it (docs/test-packets.md).

    uv run poe corpus                  # development packets, replay mode (no network)
    uv run poe corpus --holdout        # holdout packets: only at the end of a milestone
    uv run poe corpus-record           # live: call providers, refresh recordings (needs keys)
    uv run poe corpus --save-baseline  # write corpus/baseline.json (scores only, committed)

A scored packet whose field accuracy drops below corpus/baseline.json fails the run.
Expected values marked "draft" are not ground truth; the report says so.
"""

import argparse
import asyncio
import json
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

from docuai.core.recording import RecordingMode
from docuai.core.settings import get_settings
from docuai.jobs.pipeline import run_packet
from docuai.jobs.providers import build_deps
from tools.corpus_score import ExpectedPacket, PacketScore, RunDocument, score

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "corpus"


async def run_one(packet_dir: Path, mode: RecordingMode, storage: Path) -> PacketScore:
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
    deps = build_deps(
        get_settings(), recordings=packet_dir / "recordings", mode=mode, storage_root=storage
    )
    run = await run_packet(files, deps)
    if run.missing_recordings:
        return base.model_copy(update={"status": "not_recorded", "problems": list(run.problems)})
    documents = [
        RunDocument(filename=d.filename, pages=d.pages, doc_type=d.info.doc_type)
        for d in run.documents
    ]
    result = score(expected, run.state, documents)
    result.problems = list(run.problems)
    return result


async def run_corpus(
    corpus: Path, *, holdout: bool, mode: RecordingMode, only: str | None = None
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
            results.append(await run_one(packet_dir, mode, Path(storage)))
    return results


def report(results: list[PacketScore]) -> dict[str, object]:
    scored = [r for r in results if r.status == "scored"]
    correct = sum(r.field_correct for r in scored)
    total = sum(r.field_total for r in scored)
    doc_correct = sum(r.document_correct for r in scored)
    doc_total = sum(r.document_total for r in scored)
    return {
        "note": "Scored against expected.json files; 'draft' expectations are not ground truth.",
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
        "packets": [
            r.model_dump(mode="json")
            | {"field_accuracy": str(r.field_accuracy) if r.field_accuracy is not None else None}
            for r in results
        ],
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
    parser.add_argument("--live", action="store_true", help="call providers and record responses")
    parser.add_argument("--packet", help="run one packet by id")
    parser.add_argument("--save-baseline", action="store_true", help="write corpus/baseline.json")
    args = parser.parse_args(argv)
    mode = RecordingMode.LIVE if args.live else RecordingMode.REPLAY
    results = asyncio.run(run_corpus(CORPUS, holdout=args.holdout, mode=mode, only=args.packet))

    name = "report.holdout.json" if args.holdout else "report.json"
    (CORPUS / name).write_text(json.dumps(report(results), indent=2, ensure_ascii=False), "utf-8")
    for r in results:
        accuracy = r.field_accuracy if r.field_accuracy is not None else "-"
        docs = f"{r.document_correct}/{r.document_total}"
        print(f"{r.packet:40} {r.status:13} fields {accuracy}  docs {docs:6} ({r.expected_status})")
    summary = report(results)
    print(f"field accuracy (scored packets): {summary['field_accuracy']}  -> corpus/{name}")
    print(f"document type accuracy: {summary['document_type_accuracy']}")

    baseline_path = CORPUS / "baseline.json"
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
