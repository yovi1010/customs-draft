"""Projection step 5: apply field and line commands, in order, onto the machine draft.

Commands are never dropped. A command whose target is gone is reported as
orphaned (CMD-01). A command whose underlying document value has changed since
the user saw it (``before``) still applies, and is reported as stale (CMD-02).
"""

from collections.abc import Mapping, Sequence

from docuai.draft.commands import (
    AddLine,
    ChooseCandidate,
    ClearValue,
    Command,
    RemoveLine,
    SetValue,
)
from docuai.draft.field_keys import LINE_FIELDS, FieldSpec, header_spec, line_spec
from docuai.draft.model import (
    ChosenBy,
    CommandOutcome,
    DraftField,
    FieldStatus,
    FieldValue,
    GoodsLine,
    ImportDeclarationDraft,
    OutcomeStatus,
)
from docuai.draft.paths import DocumentPath, HeaderPath, LinePath
from docuai.draft.slots import normalize_value

type FieldCommand = SetValue | ChooseCandidate | ClearValue


def apply_commands(
    machine: ImportDeclarationDraft, commands: Sequence[Command]
) -> tuple[ImportDeclarationDraft, tuple[CommandOutcome, ...]]:
    header = dict(machine.header)
    lines = {line.line_key: dict(line.fields) for line in machine.lines}
    sources = {line.line_key: line.source_document_id for line in machine.lines}
    machine_lines = {line.line_key: line.fields for line in machine.lines}
    outcomes: list[CommandOutcome] = []

    for command in commands:
        path = command.path
        if isinstance(path, DocumentPath):
            continue  # applied in step 1 (documents.py)
        if isinstance(command, AddLine) and isinstance(path, LinePath):
            status = OutcomeStatus.NOOP if path.line_key in lines else OutcomeStatus.APPLIED
            lines.setdefault(path.line_key, {spec.name: DraftField() for spec in LINE_FIELDS})
            sources.setdefault(path.line_key, None)
            outcomes.append(_outcome(command, status))
        elif isinstance(command, RemoveLine) and isinstance(path, LinePath):
            found = lines.pop(path.line_key, None) is not None
            outcomes.append(_outcome(command, _applied_or_orphaned(found)))
        elif isinstance(command, SetValue | ChooseCandidate | ClearValue):
            if isinstance(path, HeaderPath):
                spec = header_spec(path.field)
                outcomes.append(_apply_field(command, spec, header, machine.header, path.field))
            elif isinstance(path, LinePath) and path.field is not None:
                spec = line_spec(path.field)
                fields = lines.get(path.line_key)
                if fields is None:
                    outcomes.append(_outcome(command, OutcomeStatus.ORPHANED))
                    continue
                before = machine_lines.get(path.line_key, {})
                outcomes.append(_apply_field(command, spec, fields, before, path.field))
            else:
                outcomes.append(_outcome(command, OutcomeStatus.ORPHANED))
        elif isinstance(command, AddLine | RemoveLine):
            outcomes.append(_outcome(command, OutcomeStatus.ORPHANED))
        else:
            outcomes.append(_outcome(command, OutcomeStatus.NOOP))

    by_key = {line.line_key: line for line in machine.lines}
    draft = machine.model_copy(
        update={
            "header": header,
            "lines": tuple(
                by_key[key].model_copy(update={"fields": fields})
                if key in by_key
                else GoodsLine(line_key=key, source_document_id=sources[key], fields=fields)
                for key, fields in lines.items()
            ),
        }
    )
    return draft, tuple(outcomes)


def _apply_field(
    command: FieldCommand,
    spec: FieldSpec | None,
    fields: dict[str, DraftField],
    machine_fields: Mapping[str, DraftField],
    name: str,
) -> CommandOutcome:
    current = fields.get(name)
    if spec is None or current is None:
        return _outcome(command, OutcomeStatus.ORPHANED)
    machine = machine_fields.get(name, DraftField())
    value: FieldValue | None
    if isinstance(command, SetValue):
        value = normalize_value(spec.kind, command.value, ".")
        if value is None:
            return _outcome(command, OutcomeStatus.INVALID)
    elif isinstance(command, ChooseCandidate):
        chosen = next(
            (c for c in current.decision.candidates if command.observation_id in c.observation_ids),
            None,
        )
        if chosen is None:
            return _outcome(command, OutcomeStatus.ORPHANED)
        value = chosen.value
    else:
        value = None
    fields[name] = DraftField(
        value=value,
        status=FieldStatus.EDITED,
        decision=current.decision.model_copy(
            update={"chosen_by": ChosenBy.USER_COMMAND, "command_id": command.command_id}
        ),
    )
    stale = not isinstance(command, ChooseCandidate) and not _same(
        spec, command.before, machine.value
    )
    return _outcome(command, OutcomeStatus.APPLIED, machine_value=machine.value, stale=stale)


def _same(spec: FieldSpec, before: str | None, machine_value: FieldValue | None) -> bool:
    seen = normalize_value(spec.kind, before, ".") if before is not None else None
    return seen == machine_value


def _applied_or_orphaned(found: bool) -> OutcomeStatus:
    return OutcomeStatus.APPLIED if found else OutcomeStatus.ORPHANED


def _outcome(
    command: Command,
    status: OutcomeStatus,
    machine_value: FieldValue | None = None,
    stale: bool = False,
) -> CommandOutcome:
    return CommandOutcome(
        command_id=command.command_id,
        kind=command.kind,
        target=command.target,
        status=status,
        before=command.before,
        machine_value=machine_value,
        stale=stale,
    )
