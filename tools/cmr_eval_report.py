"""Rows, usage and the printed summary of the CMR evaluation (tools/cmr_eval.py).

The summary follows the gold set's own score log: accuracy per field and overall,
printed vs handwritten, "close" (a wrong name >= 70 % similar), correct-or-flagged and
silent errors (wrong, and DocuAI didn't mark it for a look: status check/decision,
a finding, an unverified citation or low confidence). The LlamaExtract column comes from
the earlier evaluation's results CSV for the same CMR and field; no call is made.
"""

import csv
from collections import Counter
from collections.abc import Callable, Iterable
from decimal import Decimal
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from docuai.core.recording import CallRecord
from tools.cmr_eval_score import (
    CLOSE,
    CORE,
    COUNTRIES,
    HEADLINE,
    NAMES,
    gold_expected,
    score_field,
)


class Call(BaseModel):
    """One recorded call a CMR's run made (live) or replayed."""

    model_config = ConfigDict(frozen=True)

    kind: str
    provider: str
    model: str
    live: bool
    pages: int = 0  # OCR pages (Mistral OCR); a vision OCR call is one page
    input_tokens: int = 0
    output_tokens: int = 0

    @classmethod
    def from_record(cls, record: CallRecord, *, live: bool) -> "Call":
        request = record.request if isinstance(record.request, dict) else {}
        response = record.response if isinstance(record.response, dict) else {}
        usage = response.get("usage") if record.kind == "llm" else None
        usage = usage if isinstance(usage, dict) else {}
        pages = request.get("pages")
        return cls(
            kind=record.kind,
            provider=str(request.get("provider", "")),
            model=str(request.get("model", "")),
            live=live,
            pages=len(pages) if isinstance(pages, list) else 0,
            input_tokens=_int(usage.get("input_tokens")),
            output_tokens=_int(usage.get("output_tokens")),
        )


def _int(value: JsonValue) -> int:
    return value if isinstance(value, int) else 0


class Reading(BaseModel):
    model_config = ConfigDict(frozen=True)

    value: Decimal | str | None
    flagged: bool


class CmrResult(BaseModel):
    case: str
    file: str
    reviewed: bool
    status: Literal["scored", "not_recorded", "error"]
    readings: dict[str, Reading] = Field(default_factory=dict)
    doc_types: list[str] = Field(default_factory=list)
    problems: list[str] = Field(default_factory=list)
    calls: list[Call] = Field(default_factory=list)


class LlamaValue(BaseModel):
    got: str
    correct: bool
    flagged: bool


class Row(BaseModel):
    case: str
    file: str
    reviewed: bool
    field: str
    status: Literal["scored", "not_extracted", "not_recorded", "error"]
    expected: str | None
    got: str | None = None
    correct: bool | None = None
    similarity: Decimal | None = None
    flagged: bool = False
    handwritten: bool = False
    hw_source: str = ""
    llama_got: str | None = None
    llama_correct: bool | None = None
    llama_flagged: bool | None = None


class GoldField(BaseModel):
    model_config = ConfigDict(extra="ignore")

    value: Decimal | str | None = None  # numbers come as JSON numbers


class GoldCmr(BaseModel):
    """One entry of gold_labels.json (only what the evaluation needs)."""

    model_config = ConfigDict(extra="ignore")

    case: str
    file: str
    doc_type: str
    reviewed: bool = False
    page_images: list[str]
    handwritten: list[str] | None = None  # the reviewer's ticks; None when not ticked
    hw_hint: list[str] = Field(default_factory=list)  # the pre-labelling hint otherwise
    fields: dict[str, GoldField]

    def handwritten_fields(self) -> tuple[frozenset[str], str]:
        """As the gold set's evaluation: a country counts as handwritten with its name."""
        if self.handwritten is not None:
            return frozenset(self.handwritten), "reviewer"
        hint = set(self.hw_hint)
        hint |= {f.replace("_name", "_country") for f in hint if f.endswith("_name")}
        return frozenset(hint), "hint"


def load_llama(path: Path) -> dict[tuple[str, str], LlamaValue]:
    """(case, field) -> LlamaExtract's reading and verdict, from eval_gold_results.csv."""
    with path.open(encoding="utf-8", newline="") as fh:
        return {
            (r["case"], r["field"]): LlamaValue(
                got=r["got"],
                correct=Decimal(r["correct"] or "0") == 1,
                flagged=r["flagged"] == "True",
            )
            for r in csv.DictReader(fh)
        }


def result_rows(
    results: list[CmrResult],
    gold: dict[str, GoldCmr],
    llama: dict[tuple[str, str], LlamaValue],
) -> list[Row]:
    rows: list[Row] = []
    for result in results:
        item = gold[result.case]
        expected = gold_expected({k: v.value for k, v in item.fields.items()})
        handwritten, source = item.handwritten_fields()
        for field, want in expected.items():
            other = llama.get((result.case, field))
            row = Row(
                case=result.case,
                file=result.file,
                reviewed=result.reviewed,
                field=field,
                status="scored",
                expected=None if want is None else str(want),
                handwritten=field in handwritten,
                hw_source=source,
                llama_got=other.got if other else None,
                llama_correct=other.correct if other else None,
                llama_flagged=other.flagged if other else None,
            )
            rows.append(_scored(row, result, want))
    return rows


def _scored(row: Row, result: CmrResult, want: str | Decimal | None) -> Row:
    if result.status == "error":  # as in the gold set's evaluation: an error is wrong
        return row.model_copy(update={"status": "error", "correct": False})
    if result.status != "scored":
        return row.model_copy(update={"status": result.status})
    reading = result.readings.get(row.field)
    if reading is None:
        return row.model_copy(update={"status": "not_extracted"})
    correct, similarity = score_field(row.field, want, reading.value)
    got = None if reading.value is None else str(reading.value)
    return row.model_copy(
        update={"got": got, "correct": correct, "similarity": similarity,
                "flagged": reading.flagged},
    )  # fmt: skip


def write_rows(rows: list[Row], path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(Row.model_fields))
        writer.writeheader()
        writer.writerows(r.model_dump(mode="json") for r in rows)


def usage_summary(results: list[CmrResult]) -> dict[str, dict[str, int]]:
    """Per kind and provider:model: calls (live / replayed), tokens and OCR pages."""
    out: dict[str, dict[str, int]] = {}
    for call in (c for r in results for c in r.calls):
        key = f"{call.kind} {call.provider}:{call.model}"
        entry = out.setdefault(key, Counter())
        entry["live_calls" if call.live else "replayed_calls"] += 1
        entry["input_tokens"] += call.input_tokens
        entry["output_tokens"] += call.output_tokens
        entry["live_input_tokens"] += call.input_tokens if call.live else 0
        entry["live_output_tokens"] += call.output_tokens if call.live else 0
        entry["pages"] += call.pages
        entry["live_pages"] += call.pages if call.live else 0
    return {key: dict(sorted(value.items())) for key, value in sorted(out.items())}


def _pct(part: int, whole: int) -> str:
    return f"{Decimal(100 * part) / whole:5.1f}%" if whole else "    -"


def _close(row: Row) -> bool:
    return (
        row.correct is False
        and row.field in NAMES
        and row.similarity is not None
        and row.similarity >= CLOSE
    )


def score_line(label: str, rows: list[Row]) -> str | None:
    if not rows:
        return None
    n = len(rows)
    ok = sum(1 for r in rows if r.correct)
    near = sum(1 for r in rows if _close(r))
    silent = sum(1 for r in rows if not r.correct and not r.flagged)
    return (
        f"  {label:34} n={n:4d}  correct {_pct(ok, n)}  close {_pct(near, n)}  "
        f"wrong {_pct(n - ok - near, n)}   correct-or-flagged {_pct(n - silent, n)}  "
        f"silent errors {silent}"
    )


def _accuracy(rows: Iterable[Row], verdict: Callable[[Row], bool | None]) -> str:
    marks = [verdict(r) for r in rows]
    scored = [m for m in marks if m is not None]
    return f"{_pct(sum(scored), len(scored))} ({len(scored)})"


def _block(title: str, rows: list[Row], llama: bool) -> list[str]:
    scored = [r for r in rows if r.correct is not None]
    absent = {r.field for r in rows if r.status == "not_extracted"}
    lines = [f"\n== {title}: {len({r.case for r in scored})} CMRs =="]
    for fields, name in ((HEADLINE, "headline, 4 comparable fields"), (COUNTRIES, "countries")):
        lines.append(f" {name}:  DocuAI" + ("   | LlamaExtract (same values)" if llama else ""))
        group = [r for r in scored if r.field in fields]
        for field in (*fields, "ALL"):
            these = group if field == "ALL" else [r for r in group if r.field == field]
            if not these and field in absent:
                lines.append(f"  {field:20} not extracted by DocuAI (no such field)")
                continue
            line = f"  {field:20} {_accuracy(these, lambda r: r.correct):14}"
            if llama:
                both = [r for r in these if r.llama_correct is not None]
                line += f"   | DocuAI {_accuracy(both, lambda r: r.correct):14}"
                line += f" Llama {_accuracy(both, lambda r: r.llama_correct)}"
            lines.append(line)
    headline = [r for r in scored if r.field in HEADLINE]
    lines.append(" printed vs handwritten (headline fields):")
    for label, part in (
        ("all fields", headline),
        ("printed", [r for r in headline if not r.handwritten]),
        ("handwritten", [r for r in headline if r.handwritten]),
        *(
            (f"  {f} {kind}", [r for r in headline if r.field == f and r.handwritten == hw])
            for f in HEADLINE
            for kind, hw in (("printed", False), ("handwritten", True))
        ),
    ):
        text = score_line(label, part)
        if text:
            lines.append(text)
    return lines


def summary_text(
    variant: str,
    models: dict[str, str],
    results: list[CmrResult],
    rows: list[Row],
    usage: dict[str, dict[str, int]],
    llama: bool,
) -> str:
    statuses = Counter(r.status for r in results)
    types = Counter(t for r in results for t in r.doc_types)
    lines = [
        f"CMR evaluation, variant {variant}: {models}",
        f"CMRs {len(results)} (reviewed {sum(r.reviewed for r in results)}), "
        f"status {dict(statuses)}",
        f"document types found: {dict(types)}",
        "consignee_country: not extracted by DocuAI (the transport schema has no field for it);"
        " sender_country = country of dispatch (taking-over place, then loading place)",
        "values the reviewer labelled '?' are not scored; '' must come back empty",
    ]
    lines += _block("all gold CMRs", rows, llama)
    lines += _block("reviewed CMRs only", [r for r in rows if r.reviewed], llama)
    lines.append("\nusage (live = paid this run, replayed = from recordings):")
    lines += [f"  {key:50} {value}" for key, value in usage.items()]
    problems = [(r.case, p) for r in results for p in r.problems]
    if problems:
        lines.append("\nproblems:")
        lines += [f"  {case:18} {problem}" for case, problem in problems]
    misses = [r for r in rows if r.correct is False and r.field in (*HEADLINE, "sender_country")]
    if misses:
        lines.append("\nmisses (flagged = DocuAI asks for a look):")
        lines += [
            f"  {r.case:18} {r.field:16} expected {r.expected!r:34} got {r.got!r:30}"
            f"{' flagged' if r.flagged else ''}"
            for r in misses
        ]
    not_scored = [f for f in CORE if f not in {r.field for r in rows if r.correct is not None}]
    if not_scored:
        lines.append(f"\nnot scored: {', '.join(not_scored)}")
    return "\n".join(lines) + "\n"
