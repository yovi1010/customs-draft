"""Findings: what the checks report (ARCHITECTURE.md §6.6).

Findings carry message keys and parameters, never text; the UI translates them.
"""

from collections.abc import Mapping
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, computed_field


class Severity(StrEnum):
    BLOCKER = "blocker"
    DECISION = "decision"
    CHECK = "check"
    INFO = "info"


class CommandTemplate(BaseModel):
    """A one-click action on a finding: the command the UI appends when it is pressed."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: str
    target: str
    payload: Mapping[str, str] = Field(default_factory=dict)
    label_key: str


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    rule_id: str
    severity: Severity
    targets: tuple[str, ...] = Field(min_length=1)
    observation_ids: tuple[str, ...] = ()
    message_key: str
    params: Mapping[str, str] = Field(default_factory=dict)
    actions: tuple[CommandTemplate, ...] = Field(default=(), max_length=3)
    impact: Decimal = Decimal(0)  # estimated value or duty affected, for ordering
    accepted: bool = False  # set by an AcceptFinding command; stays on the export cover sheet

    @computed_field  # type: ignore[prop-decorator]
    @property
    def finding_id(self) -> str:
        """Deterministic: the same problem on the same target is the same finding."""
        return f"{self.rule_id}:{self.targets[0]}"
