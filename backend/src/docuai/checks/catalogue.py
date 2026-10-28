"""The rule catalogue (ARCHITECTURE.md §9.1): small pure functions, registered with metadata.

Each rule reads the projected draft and returns findings. Rules never change the
draft and never call each other. Tolerances come from ``tolerances.yaml``.
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from importlib.resources import files

import yaml
from pydantic import BaseModel, ConfigDict

from docuai.draft.findings import Finding, Severity
from docuai.draft.model import (
    ActiveDocument,
    CommandOutcome,
    FileFailure,
    ImportDeclarationDraft,
    SecondReading,
    UnreadValue,
)
from docuai.draft.taric import CodeLookup


class Tolerance(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    absolute: Decimal = Decimal(0)
    relative: Decimal = Decimal(0)
    # Rule data: the document types a rule compares or looks for.
    document_types: tuple[str, ...] = ()
    codes: tuple[str, ...] = ()  # e.g. the Incoterms a rule applies to
    measure_types: tuple[str, ...] = ()  # TARIC measure types, e.g. 142 tariff preference
    maximum: Mapping[str, Decimal] = {}  # per document type: the largest plausible value
    per_package: Decimal = Decimal(0)  # the least plausible gross mass of one package, kg
    code_digits: tuple[int, ...] = ()  # lengths of a number read as a commodity code

    def allows(self, value: Decimal, reference: Decimal) -> bool:
        return abs(value - reference) <= max(self.absolute, self.relative * abs(reference))


class Tolerances(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: int
    rules: Mapping[str, Tolerance]

    def for_rule(self, rule_id: str) -> Tolerance:
        return self.rules.get(rule_id, Tolerance())


def load_tolerances(text: str | None = None) -> Tolerances:
    """Parse the bundled ``tolerances.yaml`` (or ``text``). Called outside project()."""
    if text is None:
        text = files(__package__).joinpath("tolerances.yaml").read_text(encoding="utf-8")
    return Tolerances.model_validate(yaml.safe_load(text))


class CheckInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    draft: ImportDeclarationDraft
    documents: tuple[ActiveDocument, ...]
    commands: tuple[CommandOutcome, ...]
    tolerances: Tolerances
    unreadable_files: tuple[str, ...] = ()
    failed_files: tuple[FileFailure, ...] = ()
    code_lookups: tuple[CodeLookup, ...] = ()
    unread_values: tuple[UnreadValue, ...] = ()  # masses in units nobody could read
    # document values that are no draft field, read differently twice (READ-01)
    second_readings: tuple[SecondReading, ...] = ()


@dataclass(frozen=True)
class Rule:
    rule_id: str
    severity: Severity
    fields: tuple[str, ...]  # registry keys the rule reads, for docs and the UI
    check: Callable[["Rule", CheckInput], Iterable[Finding]]

    @property
    def message_key(self) -> str:
        return f"workspace.finding.{self.rule_id}"


_SEVERITY_RANK = {Severity.BLOCKER: 0, Severity.DECISION: 1, Severity.CHECK: 2, Severity.INFO: 3}


def run_checks(rules: Iterable[Rule], check_input: CheckInput) -> tuple[Finding, ...]:
    """All findings, one per finding_id, ordered by severity, then impact, then id."""
    unique: dict[str, Finding] = {}
    for rule in rules:
        for finding in rule.check(rule, check_input):
            unique.setdefault(finding.finding_id, finding)
    return tuple(
        sorted(
            unique.values(),
            key=lambda f: (_SEVERITY_RANK[f.severity], -f.impact, f.finding_id),
        )
    )
