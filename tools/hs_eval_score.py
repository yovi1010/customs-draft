"""The HS evaluation set (corpus/hs_eval/cases.yaml) and how a run of it is scored.

Each case is run N times (samples). A sample scores on its first suggested code: the
whole 10 digits, the first 8 (CN) and the first 6 (HS); "top 3" counts a sample whose
expected code is anywhere in its suggestions. Agreement is, per case, the share of
samples whose first code is the most common one (no answer counts as an answer).
"""

from collections import Counter
from datetime import date
from decimal import Decimal
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

NO_ANSWER = "-"


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class HsCase(_Frozen):
    id: str
    description: str
    origin: str | None = None
    code: str  # 10 digits, the code the goods are declared under on that date
    on: date = Field(alias="date")  # YAML reads a bare `on` key as true
    source: str  # where the code comes from (nomenclature, a filed declaration)
    exclude: tuple[str, ...] = ()  # passage references retrieval must not show (leakage)

    @field_validator("code")
    @classmethod
    def _ten_digits(cls, value: str) -> str:
        if not (value.isdigit() and len(value) == 10):
            raise ValueError(f"code must be 10 digits, got {value!r}")
        return value


class HsCaseFile(_Frozen):
    version: int
    cases: tuple[HsCase, ...]


def load_cases(path: Path) -> HsCaseFile:
    cases = HsCaseFile.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    ids = [case.id for case in cases.cases]
    duplicates = sorted(i for i, n in Counter(ids).items() if n > 1)
    if duplicates:
        raise ValueError(f"duplicate case ids: {duplicates}")
    return cases


class SampleResult(_Frozen):
    sample: int
    codes: tuple[str, ...] = ()  # suggested codes, best first
    error: str | None = None  # the call failed (provider, recording missing, bad answer)
    missing: bool = False  # replay mode and no recording

    @property
    def top(self) -> str:
        return self.codes[0] if self.codes else NO_ANSWER


class CaseResult(_Frozen):
    id: str
    description: str
    expected: str
    samples: tuple[SampleResult, ...]
    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def agreement(self) -> Decimal:
        if not self.samples:
            return Decimal(0)
        _, most = Counter(s.top for s in self.samples).most_common(1)[0]
        return Decimal(most) / len(self.samples)


class Rates(_Frozen):
    exact10: Decimal
    prefix8: Decimal
    prefix6: Decimal
    top3: Decimal


class EvalSummary(_Frozen):
    cases: int
    samples: int
    answered: int
    errors: int
    missing: int
    counts: dict[str, int] = Field(description="exact10, prefix8, prefix6, top3: samples")
    rates: Rates | None
    mean_agreement: Decimal | None
    unanimous_cases: int
    input_tokens: int
    output_tokens: int


def summarize(results: list[CaseResult]) -> EvalSummary:
    pairs = [(r.expected, s) for r in results for s in r.samples]
    counts = {
        "exact10": sum(1 for code, s in pairs if s.top == code),
        "prefix8": sum(1 for code, s in pairs if s.top[:8] == code[:8]),
        "prefix6": sum(1 for code, s in pairs if s.top[:6] == code[:6]),
        "top3": sum(1 for code, s in pairs if code in s.codes[:3]),
    }
    total = len(pairs)
    rates = (
        Rates(**{name: _rate(count, total) for name, count in counts.items()}) if total else None
    )
    agreements = [r.agreement for r in results if r.samples]
    return EvalSummary(
        cases=len(results),
        samples=total,
        answered=sum(1 for _, s in pairs if s.codes),
        errors=sum(1 for _, s in pairs if s.error is not None),
        missing=sum(1 for _, s in pairs if s.missing),
        counts=counts,
        rates=rates,
        mean_agreement=(
            (sum(agreements, Decimal(0)) / len(agreements)).quantize(Decimal("0.001"))
            if agreements
            else None
        ),
        unanimous_cases=sum(1 for a in agreements if a == 1),
        input_tokens=sum(r.input_tokens for r in results),
        output_tokens=sum(r.output_tokens for r in results),
    )


def _rate(count: int, total: int) -> Decimal:
    return (Decimal(count) / total).quantize(Decimal("0.001"))


def case_line(result: CaseResult) -> str:
    """One printed row: the expected code, each sample's first code and how it scored."""
    marks = " ".join(f"{s.top}{_mark(result.expected, s)}" for s in result.samples)
    return f"{result.id:28} {result.expected}  {marks}"


def _mark(expected: str, sample: SampleResult) -> str:
    if sample.missing:
        return "?"
    if sample.top == expected:
        return "="
    if expected in sample.codes[:3]:
        return "3"
    if sample.top[:8] == expected[:8]:
        return "8"
    return "6" if sample.top[:6] == expected[:6] else "x"
