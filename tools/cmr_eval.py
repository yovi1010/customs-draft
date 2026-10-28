"""CMR accuracy against a hand-labelled gold set, through the production pipeline.

    uv run poe cmr-eval --gold <gold_labels.json> --limit 10            # replay (free)
    uv run poe cmr-eval --gold <gold_labels.json> --limit 10 --live     # record what's missing
    uv run poe cmr-eval --gold <gold_labels.json> --ocr anthropic:claude-opus-5-5 --live

Each gold CMR's rendered page image(s) go through ``run_packet`` as a one-file packet,
like a dropped file: OCR, segmentation, the transport extractor, the projection. ``--ocr``
picks the page reader (default: the decided one, Settings.ocr_model). Calls are
recorded per variant under ``<data>/recordings/<variant>``, so a re-run replays for free
and a live run only pays for what isn't recorded. The scoring rules are the gold set's
own (tools/cmr_eval_score.py); results and a summary go to ``<data>/<variant>/``.
Gold values and document data stay in the data directory (git-ignored), never in git.
"""

import argparse
import asyncio
import json
import sys
import tempfile
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import get_args

from docuai.core.recording import CallRecord, FileRecorder, RecordingMode
from docuai.core.settings import Settings, get_settings
from docuai.draft.model import DraftField, FieldStatus
from docuai.ingest.vision_ocr import VisionOcr
from docuai.jobs.pipeline import PacketRun, run_packet
from docuai.jobs.providers import build_deps, llm_role
from docuai.llm.interface import Effort
from tools.cmr_eval_report import (
    Call,
    CmrResult,
    GoldCmr,
    Reading,
    load_llama,
    result_rows,
    summary_text,
    usage_summary,
    write_rows,
)

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "cmr_eval"

# DocuAI's reading of each gold field: a draft header field, or an observed document key.
HEADER_FIELDS = {
    "gross_weight_kg": "gross_mass_kg",
    "packages_count": "packages_count",
    "sender_country": "country_of_dispatch",  # code's country of the taking-over place
}
DOCUMENT_FIELDS = {"sender_name": "document.shipper", "consignee_name": "document.consignee"}
FLAGGED_STATUSES = frozenset({FieldStatus.CHECK, FieldStatus.DECISION})


def load_gold(path: Path, limit: int | None) -> list[GoldCmr]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    gold = [GoldCmr.model_validate(item) for item in raw]
    cmrs = [g for g in gold if g.doc_type == "cmr"]
    return cmrs[:limit] if limit is not None else cmrs


class MeteredRecorder:
    """A FileRecorder that notes every call it answers (replayed) or stores (live)."""

    def __init__(self, root: Path) -> None:
        self._inner = FileRecorder(root)
        self.calls: list[Call] = []

    async def get(self, kind: str, key: str) -> CallRecord | None:
        record = await self._inner.get(kind, key)
        if record is not None:
            self.calls.append(Call.from_record(record, live=False))
        return record

    async def put(self, record: CallRecord) -> None:
        await self._inner.put(record)
        self.calls.append(Call.from_record(record, live=True))


def _header_reading(field: DraftField) -> Reading:
    flagged = (
        field.status in FLAGGED_STATUSES
        or bool(field.decision.finding_ids)
        or any(not c.verified for c in field.decision.candidates)
    )
    return Reading(value=field.value, flagged=flagged)


def readings(run: PacketRun, check_below: Decimal) -> dict[str, Reading]:
    """What DocuAI read for each gold field, and whether it asks for a look at it."""
    header = run.state.draft.header
    out = {name: _header_reading(header[key]) for name, key in HEADER_FIELDS.items()}
    for name, key in DOCUMENT_FIELDS.items():
        found = [o for o in run.observations if o.field_key == key]
        if not found:
            out[name] = Reading(value=None, flagged=False)
            continue
        values = {o.normalized_value or o.raw_value for o in found}
        first = found[0]
        # A second look that read it differently (READ-01 on the document's value).
        target = f"documents[{first.source.document_id}].{key.removeprefix('document.')}"
        doubted = any(target in f.targets for f in run.state.findings)
        flagged = len(values) > 1 or not first.verified or first.confidence < check_below or doubted
        out[name] = Reading(value=first.normalized_value or first.raw_value, flagged=flagged)
    return out


async def run_cmr(
    item: GoldCmr,
    gold_dir: Path,
    settings: Settings,
    mode: RecordingMode,
    recordings: Path,
    storage: Path,
    effort: Effort | None,
) -> CmrResult:
    recorder = MeteredRecorder(recordings)
    deps = build_deps(settings, recorder=recorder, mode=mode, storage_root=storage)
    if effort is not None:  # the page reader at another effort
        reader = llm_role(settings, settings.ocr_model, recorder, mode)
        deps = replace(deps, ocr=VisionOcr(reader.client, reader.model, effort))
    files = [(Path(p).name, (gold_dir / p).read_bytes()) for p in item.page_images]
    base = CmrResult(case=item.case, file=item.file, reviewed=item.reviewed, status="scored")
    try:
        run = await run_packet(files, deps)
    except Exception as exc:  # one CMR's failure is reported, the evaluation goes on
        problem = f"{type(exc).__name__}: {exc}"
        failed = {"status": "error", "problems": [problem], "calls": recorder.calls}
        return base.model_copy(update=failed)
    update: dict[str, object] = {
        "calls": recorder.calls,
        "doc_types": [d.info.doc_type for d in run.documents],
        "problems": list(run.problems),
    }
    if run.missing_recordings:
        update["status"] = "not_recorded"
    else:
        update["readings"] = readings(run, deps.precedence.check_below_confidence)
    return base.model_copy(update=update)


async def run_all(
    gold: list[GoldCmr],
    gold_dir: Path,
    settings: Settings,
    mode: RecordingMode,
    recordings: Path,
    effort: Effort | None,
    workers: int,
) -> list[CmrResult]:
    limit = asyncio.Semaphore(workers)
    with tempfile.TemporaryDirectory() as storage:

        async def one(item: GoldCmr) -> CmrResult:
            async with limit:
                result = await run_cmr(
                    item, gold_dir, settings, mode, recordings, Path(storage), effort
                )
            print(f"  {item.case:18} {result.status:12} {','.join(result.doc_types) or '-'}")
            return result

        return list(await asyncio.gather(*(one(item) for item in gold)))


def variant_name(ocr: str, effort: Effort | None = None) -> str:
    return "ocr-" + ocr.replace(":", "-") + (f"-{effort}" if effort else "")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="cmr-eval")
    parser.add_argument("--gold", type=Path, required=True, help="gold_labels.json")
    parser.add_argument("--llama", type=Path, help="eval_gold_results.csv to compare with")
    parser.add_argument("--limit", type=int, help="only the first N gold CMRs")
    parser.add_argument("--live", action="store_true", help="call providers for missing calls")
    parser.add_argument("--ocr", help="page reader as provider:model (default: the decided one)")
    parser.add_argument(
        "--ocr-effort", choices=get_args(Effort.__value__), help="the vision model's effort"
    )
    parser.add_argument("--variant", help="name of the run (default: from --ocr)")
    parser.add_argument("--data", type=Path, default=DATA, help="recordings and reports")
    parser.add_argument("--workers", type=int, default=4, help="CMRs run at once")
    args = parser.parse_args(argv)
    mode = RecordingMode.LIVE if args.live else RecordingMode.REPLAY
    names = ("ocr_model", "segment_model", "extract_model")
    decided = {name: Settings.model_fields[name].default for name in names}
    settings = get_settings().model_copy(
        update=decided | ({"ocr_model": args.ocr} if args.ocr else {})
    )
    variant = args.variant or variant_name(settings.ocr_model, args.ocr_effort)
    gold = load_gold(args.gold, args.limit)
    print(f"{len(gold)} gold CMRs, variant {variant}, {mode.value}")
    results = asyncio.run(
        run_all(
            gold,
            args.gold.parent,
            settings,
            mode,
            args.data / "recordings" / variant,
            args.ocr_effort,
            args.workers,
        )
    )
    llama = load_llama(args.llama) if args.llama else {}
    rows = result_rows(results, {g.case: g for g in gold}, llama)
    out = args.data / variant
    out.mkdir(parents=True, exist_ok=True)
    write_rows(rows, out / "results.csv")
    models = {
        "ocr": settings.ocr_model + (f" (effort {args.ocr_effort})" if args.ocr_effort else ""),
        "segment": settings.segment_model,
        "extract": settings.extract_model,
    }
    usage = usage_summary(results)
    text = summary_text(variant, models, results, rows, usage, bool(llama))
    (out / "summary.txt").write_text(text, encoding="utf-8")
    report = {"variant": variant, "models": models, "usage": usage,
              "cmrs": [r.model_dump(mode="json", exclude={"calls"}) for r in results]}  # fmt: skip
    (out / "run.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), "utf-8")
    print(text)
    print(f"details: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
