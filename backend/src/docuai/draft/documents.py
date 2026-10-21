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
from docuai.draft.model import ActiveDocument, CommandOutcome, OutcomeStatus
from docuai.draft.paths import DocumentPath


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
