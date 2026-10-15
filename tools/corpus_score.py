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


class ExpectedPacket(BaseModel):
    """expected.json; the JSON Schema has already validated it (tools/check_corpus.py)."""

    packet: str
    status: Literal["draft", "verified"]
    split: Literal["development", "holdout"]
    header: dict[str, str]
    lines: list[ExpectedLine]
    findings: ExpectedFindings
    ignore: list[str] = Field(default_factory=list)


class HsScore(BaseModel):
    total: int = 0
    exact10: int = 0
    prefix8: int = 0
    prefix6: int = 0


class PacketScore(BaseModel):
    packet: str
    split: str
    expected_status: str
    status: Literal["scored", "not_recorded", "no_files", "error"]
    field_correct: int = 0
    field_total: int = 0
    hs: HsScore = Field(default_factory=HsScore)
    finding_recall: Decimal | None = None
    finding_precision: Decimal | None = None
    misses: list[str] = Field(default_factory=list)
    problems: list[str] = Field(default_factory=list)

    @property
    def field_accuracy(self) -> Decimal | None:
        if not self.field_total:
            return None
        return (Decimal(self.field_correct) / Decimal(self.field_total)).quantize(Decimal("0.001"))


def score(expected: ExpectedPacket, state: DraftState) -> PacketScore:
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
    raised = {f.rule_id for f in state.findings if not f.accepted}
    must, must_not = set(expected.findings.must), set(expected.findings.must_not)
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
