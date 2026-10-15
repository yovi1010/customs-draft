"""User decisions as append-only commands (ARCHITECTURE.md §6.5).

A command is never edited or deleted; undo is a ``Revert``. Automatic actions
use ``system:<name>`` actors and are never disguised as a user. Commands are
never pre-filled with machine values: ``before`` records what the user saw.
"""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from docuai.draft.paths import TargetPath, parse_target

# A user id (usr-…) or an automatic actor (system:<name>).
ACTOR_PATTERN = r"^(usr-[A-Za-z0-9_-]+|system:[a-z][a-z0-9_]*)$"


class _CommandBase(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    command_id: str
    packet_id: str
    actor: str = Field(pattern=ACTOR_PATTERN)
    created_at: datetime
    target: str
    before: str | None = None  # the projected value the user saw, as a normalised string

    @property
    def path(self) -> TargetPath:
        return parse_target(self.target)

    @property
    def is_system(self) -> bool:
        return self.actor.startswith("system:")


class SetValue(_CommandBase):
    kind: Literal["SetValue"] = "SetValue"
    value: str  # normalised: "." decimals, no grouping, codes without spaces


class ChooseCandidate(_CommandBase):
    kind: Literal["ChooseCandidate"] = "ChooseCandidate"
    observation_id: str


class ClearValue(_CommandBase):
    kind: Literal["ClearValue"] = "ClearValue"


class SetDocumentType(_CommandBase):
    kind: Literal["SetDocumentType"] = "SetDocumentType"
    doc_type: str


class ExcludeDocument(_CommandBase):
    kind: Literal["ExcludeDocument"] = "ExcludeDocument"


class SupersedeDocument(_CommandBase):
    """``target`` is the old document; it is replaced by ``new_document_id``."""

    kind: Literal["SupersedeDocument"] = "SupersedeDocument"
    new_document_id: str


class AddLine(_CommandBase):
    """``target`` is ``lines[manual-<uuid>]``."""

    kind: Literal["AddLine"] = "AddLine"


class RemoveLine(_CommandBase):
    kind: Literal["RemoveLine"] = "RemoveLine"


class AcceptSuggestion(_CommandBase):
    kind: Literal["AcceptSuggestion"] = "AcceptSuggestion"
    suggestion_id: str


class AcceptFinding(_CommandBase):
    """Keep the draft's value as is; the finding stays on the export cover sheet."""

    kind: Literal["AcceptFinding"] = "AcceptFinding"
    finding_id: str
    note: str | None = None


class MarkReviewed(_CommandBase):
    kind: Literal["MarkReviewed"] = "MarkReviewed"


class SetGrouping(_CommandBase):
    kind: Literal["SetGrouping"] = "SetGrouping"
    enabled: bool


class Revert(_CommandBase):
    kind: Literal["Revert"] = "Revert"
    reverted_command_id: str


type Command = Annotated[
    SetValue
    | ChooseCandidate
    | ClearValue
    | SetDocumentType
    | ExcludeDocument
    | SupersedeDocument
    | AddLine
    | RemoveLine
    | AcceptSuggestion
    | AcceptFinding
    | MarkReviewed
    | SetGrouping
    | Revert,
    Field(discriminator="kind"),
]
