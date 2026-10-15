"""project(): facts + commands -> draft. Pure and deterministic, no I/O (ARCHITECTURE.md §7).

Steps: 1 documents · 2 slots · 3 lines · 4 precedence · 5 commands · 8 checks.
Steps 6 (derived values) and 7 (grouping) arrive in M2/M3.
"""

from pydantic import BaseModel, ConfigDict

from docuai.draft.apply_commands import apply_commands
from docuai.draft.commands import Command
from docuai.draft.documents import DocumentInfo, effective_commands, resolve_documents
from docuai.draft.model import DraftState
from docuai.draft.precedence import PrecedenceTable, machine_draft
from docuai.draft.slots import build_slots
from docuai.facts.observations import Observation


class ProjectionInputs(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    documents: tuple[DocumentInfo, ...]
    observations: tuple[Observation, ...]
    commands: tuple[Command, ...]  # in append order
    precedence: PrecedenceTable


def project(inputs: ProjectionInputs) -> DraftState:
    commands = effective_commands(inputs.commands)
    documents, document_outcomes = resolve_documents(inputs.documents, commands)
    slots = build_slots(inputs.observations, inputs.documents, documents)
    draft, field_outcomes = apply_commands(machine_draft(slots, inputs.precedence), commands)
    by_id = {outcome.command_id: outcome for outcome in (*document_outcomes, *field_outcomes)}
    outcomes = tuple(by_id[c.command_id] for c in commands if c.command_id in by_id)
    return DraftState(draft=draft, documents=documents, commands=outcomes, findings=())
