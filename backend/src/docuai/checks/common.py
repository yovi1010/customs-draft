"""Helpers shared by the rules: reading draft fields and the usual actions."""

from decimal import Decimal

from docuai.draft.findings import CommandTemplate
from docuai.draft.model import DraftField

ENTER_VALUE = "workspace.action.enter_value"
KEEP_AS_IS = "workspace.action.keep_as_is"
USE_DOCUMENT_VALUE = "workspace.action.use_document_value"
USE_BOTH = "workspace.action.use_both_documents"


def decimal(field: DraftField | None) -> Decimal | None:
    return field.value if field is not None and isinstance(field.value, Decimal) else None


def ids(*fields: DraftField | None) -> tuple[str, ...]:
    return tuple(
        oid
        for field in fields
        if field
        for c in field.decision.candidates
        for oid in c.observation_ids
    )


def actions(target: str) -> tuple[CommandTemplate, ...]:
    return (
        CommandTemplate(kind="SetValue", target=target, label_key=ENTER_VALUE),
        CommandTemplate(kind="AcceptFinding", target=target, label_key=KEEP_AS_IS),
    )
