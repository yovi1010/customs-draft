"""Score one projected draft against a corpus packet's expected.json (docs/test-packets.md)."""

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from docuai.draft.field_keys import header_spec, line_spec
from docuai.draft.model import DraftState, FieldValue, GoodsLine
from docuai.draft.slots import normalize_value


class LineMatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description_contains: str | None = None
    article_no: str | None = None
    row: int | None = None


class ExpectedLine(BaseModel):
    model_config = ConfigDict(extra="allow")

    match: LineMatch

    def fields(self) -> dict[str, str]:
        extra = self.model_extra or {}
        return {name: str(value) for name, value in extra.items()}


class ExpectedFindings(BaseModel):
    must: list[str]
    must_not: list[str]


class ExpectedDocument(BaseModel):
    model_config = ConfigDict(extra="ignore")

    file: str
    pages: str | None = None
    type: str

    def page_range(self) -> tuple[int, int] | None:
        if self.pages is None:
            return None
        first, _, last = self.pages.partition("-")
        return int(first), int(last or first)


class RunDocument(BaseModel):
    """How the pipeline split and typed a file (from jobs.pipeline.DocumentRun)."""

    filename: str
    pages: tuple[int, int]
    doc_type: str


class ExpectedPacket(BaseModel):
    """expected.json; the JSON Schema has already validated it (tools/check_corpus.py)."""

    packet: str
    status: Literal["draft", "verified"]
    split: Literal["development", "holdout"]
    declaration_date: str | None = None
    documents: list[ExpectedDocument]
    header: dict[str, str]
    lines: list[ExpectedLine]
    findings: ExpectedFindings
    ignore: list[str] = Field(default_factory=list)


class HsScore(BaseModel):
    total: int = 0
    exact10: int = 0
    prefix8: int = 0
    prefix6: int = 0


class ModelUsage(BaseModel):
    """One model's share of a packet's LLM calls (recorded usage, also when replayed)."""

    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    live_calls: int = 0
    live_latency_ms: int = 0  # summed over the live calls; they overlap within a packet


class PacketScore(BaseModel):
    packet: str
    split: str
    expected_status: str
    status: Literal["scored", "not_recorded", "no_files", "error"]
    field_correct: int = 0
    field_total: int = 0
    hs: HsScore = Field(default_factory=HsScore)
    document_correct: int = 0
    document_total: int = 0
    # Boundaries: where documents start inside a file (page 1 is not counted).
    boundaries_found: int = 0  # expected and found
    boundaries_extra: int = 0  # found, not expected
    boundaries_missed: int = 0  # expected, not found
    files_split_right: int = 0  # every page range of the file as expected
    files_total: int = 0
    finding_recall: Decimal | None = None
    finding_precision: Decimal | None = None
    # Counts behind them, so the corpus total is a ratio of sums, not a mean of ratios.
    findings_expected: int = 0
    findings_expected_raised: int = 0
    findings_raised: int = 0
    findings_forbidden_raised: int = 0
    misses: list[str] = Field(default_factory=list)
    problems: list[str] = Field(default_factory=list)
    llm_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    # Wall time of the live calls (0 when replayed); calls within a packet overlap.
    llm_latency_ms: int = 0
    seconds: Decimal | None = None  # wall-clock drop-to-draft time, with --fresh
    live_seconds: Decimal | None = None  # wall clock of a --live run (replayed calls included)
    by_model: dict[str, ModelUsage] = Field(default_factory=dict)  # "provider:model" →
    xml_problems: list[str] | None = None  # None: not tried; []: complete and valid BG415A

    @property
    def field_accuracy(self) -> Decimal | None:
        if not self.field_total:
            return None
        return (Decimal(self.field_correct) / Decimal(self.field_total)).quantize(Decimal("0.001"))


def score_documents(
    result: "PacketScore", expected: list[ExpectedDocument], run: list[RunDocument]
) -> None:
    """Document type accuracy: a file without pages in expected.json is one whole document."""
    for document in expected:
        in_file = [d for d in run if d.filename == document.file]
        wanted = document.page_range()
        if wanted is None:
            found = in_file[0] if len(in_file) == 1 else None
        else:
            found = next((d for d in in_file if d.pages == wanted), None)
        got = found.doc_type if found else f"split into {len(in_file)} documents"
        result.document_total += 1
        if found is not None and found.doc_type == document.type:
            result.document_correct += 1
        else:
            pages = f" p{document.pages}" if document.pages else ""
            result.misses.append(
                f"document {document.file}{pages}: expected {document.type}, got {got}"
            )


def score_boundaries(
    result: "PacketScore", expected: list[ExpectedDocument], run: list[RunDocument]
) -> None:
    """Page ranges per file, independent of the type: a document without pages is the file."""
    for filename in dict.fromkeys(d.file for d in expected):
        in_file = [d.pages for d in run if d.filename == filename]
        if not in_file:
            continue
        last = max(pages[1] for pages in in_file)
        wanted = {d.page_range() or (1, last) for d in expected if d.file == filename}
        starts = {first for first, _ in wanted} - {1}
        found = {first for first, _ in in_file} - {1}
        result.boundaries_found += len(starts & found)
        result.boundaries_extra += len(found - starts)
        result.boundaries_missed += len(starts - found)
        result.files_total += 1
        if set(in_file) == wanted:
            result.files_split_right += 1
        else:
            got = ", ".join(f"{a}-{b}" for a, b in sorted(in_file))
            want = ", ".join(f"{a}-{b}" for a, b in sorted(wanted))
            result.misses.append(f"boundaries {filename}: expected {want}, got {got}")


def score(
    expected: ExpectedPacket, state: DraftState, documents: list[RunDocument] | None = None
) -> PacketScore:
    result = PacketScore(
        packet=expected.packet,
        split=expected.split,
        expected_status=expected.status,
        status="scored",
    )
    for name, want in expected.header.items():
        if f"header.{name}" in expected.ignore:
            continue
        field = state.draft.header.get(name)
        _compare(result, f"header.{name}", name, want, field.value if field else None, line=False)
    used: set[str] = set()
    for index, line in enumerate(expected.lines, start=1):
        found = _match(line.match, state.draft.lines, used)
        if found is not None:
            used.add(found.line_key)
        for name, want in line.fields().items():
            if f"lines.{name}" in expected.ignore:
                continue
            got = found.fields[name].value if found and name in found.fields else None
            if name == "commodity_code":
                _score_hs(result.hs, want, got)
            else:
                _compare(result, f"lines[{index}].{name}", name, want, got, line=True)
    if documents is not None:
        score_documents(result, expected.documents, documents)
        score_boundaries(result, expected.documents, documents)
    raised = {f.rule_id for f in state.findings if not f.accepted}
    must, must_not = set(expected.findings.must), set(expected.findings.must_not)
    result.findings_expected, result.findings_expected_raised = len(must), len(must & raised)
    result.findings_raised, result.findings_forbidden_raised = len(raised), len(must_not & raised)
    if must:
        result.finding_recall = _ratio(len(must & raised), len(must))
    if raised:
        result.finding_precision = Decimal(1) - _ratio(len(must_not & raised), len(raised))
    result.misses.extend(f"finding {rule} not raised" for rule in sorted(must - raised))
    result.misses.extend(
        f"finding {rule} raised but must not be" for rule in sorted(must_not & raised)
    )
    return result


def _compare(
    result: PacketScore, path: str, name: str, want: str, got: FieldValue | None, *, line: bool
) -> None:
    spec = line_spec(name) if line else header_spec(name)
    expected = normalize_value(spec.kind, want, ".") if spec else want
    correct = got is not None and (
        str(got).casefold() == str(expected).casefold() if isinstance(got, str) else got == expected
    )
    result.field_total += 1
    if correct:
        result.field_correct += 1
    else:
        result.misses.append(f"{path}: expected {want}, got {got}")


def _score_hs(hs: HsScore, want: str, got: FieldValue | None) -> None:
    hs.total += 1
    code = str(got) if got is not None else ""
    hs.exact10 += int(code == want)
    hs.prefix8 += int(code[:8] == want[:8] and len(code) >= 8)
    hs.prefix6 += int(code[:6] == want[:6] and len(code) >= 6)


def _match(match: LineMatch, lines: tuple[GoodsLine, ...], used: set[str]) -> GoodsLine | None:
    free = [line for line in lines if line.line_key not in used]
    if match.description_contains is not None:
        needle = match.description_contains.casefold()
        return next((ln for ln in free if needle in _text(ln, "description").casefold()), None)
    if match.article_no is not None:
        return next((ln for ln in free if _text(ln, "article_no") == match.article_no), None)
    if match.row is not None and 0 < match.row <= len(lines):
        candidate = lines[match.row - 1]
        return candidate if candidate.line_key not in used else None
    return None


def _text(line: GoodsLine, name: str) -> str:
    field = line.fields.get(name)
    return str(field.value) if field and field.value is not None else ""


def _ratio(part: int, whole: int) -> Decimal:
    return (Decimal(part) / Decimal(whole)).quantize(Decimal("0.001"))
