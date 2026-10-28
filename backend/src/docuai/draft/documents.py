"""Projection step 1: apply document commands to get the active documents (§7)."""

from collections.abc import Iterable, Sequence

from pydantic import BaseModel, ConfigDict

from docuai.core.numbers import DecimalSeparator
from docuai.draft.commands import (
    Command,
    ExcludeDocument,
    Revert,
    SetDocumentType,
    SupersedeDocument,
)
from docuai.draft.document_types import load_document_types
from docuai.draft.field_keys import first_reading_key
from docuai.draft.model import ActiveDocument, CommandOutcome, OutcomeStatus
from docuai.draft.paths import DocumentPath
from docuai.facts.observations import Observation


class DocumentInfo(BaseModel):
    """A document as segmented and classified, before any user command."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    document_id: str
    doc_type: str
    decimal_separator: DecimalSeparator | None = None
    error: str | None = None  # the document was segmented, but reading it failed (DOC-05)


def effective_commands(commands: Sequence[Command]) -> tuple[Command, ...]:
    """Drop reverted commands. A reverted Revert re-enables its target."""
    reverted: set[str] = set()
    for command in reversed(commands):
        if command.command_id in reverted:
            continue
        if isinstance(command, Revert):
            reverted.add(command.reverted_command_id)
    return tuple(c for c in commands if c.command_id not in reverted and not isinstance(c, Revert))


def resolve_documents(
    documents: Iterable[DocumentInfo], commands: Sequence[Command]
) -> tuple[tuple[ActiveDocument, ...], tuple[CommandOutcome, ...]]:
    by_id = {
        doc.document_id: ActiveDocument(
            document_id=doc.document_id, doc_type=doc.doc_type, error=doc.error
        )
        for doc in documents
    }
    outcomes: list[CommandOutcome] = []
    for command in commands:
        if not isinstance(command, SetDocumentType | ExcludeDocument | SupersedeDocument):
            continue
        path = command.path
        current = by_id.get(path.document_id) if isinstance(path, DocumentPath) else None
        if current is None:
            outcomes.append(_outcome(command, OutcomeStatus.ORPHANED))
            continue
        if isinstance(command, SetDocumentType):
            by_id[current.document_id] = current.model_copy(update={"doc_type": command.doc_type})
        elif isinstance(command, ExcludeDocument):
            by_id[current.document_id] = current.model_copy(update={"excluded": True})
        elif command.new_document_id not in by_id:
            outcomes.append(_outcome(command, OutcomeStatus.ORPHANED))
            continue
        else:
            by_id[current.document_id] = current.model_copy(
                update={"superseded_by": command.new_document_id}
            )
        outcomes.append(_outcome(command, OutcomeStatus.APPLIED))
    return tuple(by_id.values()), tuple(outcomes)


def _outcome(command: Command, status: OutcomeStatus) -> CommandOutcome:
    return CommandOutcome(
        command_id=command.command_id, kind=command.kind, target=command.target, status=status
    )


def current_observations(
    observations: Iterable[Observation],
    active: Iterable[ActiveDocument],
    commands: Iterable[Command],
) -> tuple[Observation, ...]:
    """A document whose type a command ever set (reverted or not) uses only the observations
    of the extractor its current type reads with: a re-read writes new observations next to
    the old ones (§3 rule 1), and the old type's stay facts, unused. Other documents use all.
    A second reading (READ-01) reads the page, not the type: it stays, and is compared with
    whatever the current extractor read for the same field."""
    retyped = {
        path.document_id
        for c in commands
        if isinstance(c, SetDocumentType) and isinstance(path := c.path, DocumentPath)
    }
    types = load_document_types()
    doc_type = {doc.document_id: doc.doc_type for doc in active}
    return tuple(
        o
        for o in observations
        if (document_id := o.source.document_id) not in retyped
        or first_reading_key(o.field_key) is not None
        or (document_id in doc_type and types.reads_with(doc_type[document_id], o.extractor))
    )
