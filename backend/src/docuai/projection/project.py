"""project(): facts + commands -> draft. Pure and deterministic, no I/O (ARCHITECTURE.md §7).

Steps: 1 documents · 2 slots · 3 lines · 4 precedence and template defaults · 6 derived
(deductions, before commands so a user edit wins) · 5 commands · 6 customs value, duty and
VAT base · 7 grouping into items, with the documents TARIC conditions require · 8 checks.
"""

from collections.abc import Mapping, Sequence

from pydantic import BaseModel, ConfigDict, Field

from docuai.checks.catalogue import CheckInput, Tolerances, run_checks
from docuai.checks.rules import RULES
from docuai.draft.apply_commands import apply_commands
from docuai.draft.commands import AcceptFinding, Command, SetDocumentType
from docuai.draft.conditions import (
    ConditionRules,
    document_requirements,
    load_condition_rules,
    with_item_documents,
)
from docuai.draft.currency import line_currencies
from docuai.draft.derived import (
    allocate_deductions,
    complete_codes,
    fill_suggested_codes,
    header_totals_from_lines,
    sum_partial_documents,
)
from docuai.draft.documents import (
    DocumentInfo,
    current_observations,
    effective_commands,
    resolve_documents,
)
from docuai.draft.duplicates import mark_duplicates
from docuai.draft.duty import DutyRules, estimate_duty, further_measures, load_duty_rules
from docuai.draft.findings import Finding
from docuai.draft.grouping import group_lines, grouping_enabled
from docuai.draft.hs import HsSuggestion
from docuai.draft.memory import CompanyMemory
from docuai.draft.model import DraftField, DraftState, FileFailure, ImportDeclarationDraft
from docuai.draft.origin_proofs import (
    OriginProofRules,
    line_documents,
    load_origin_proof_rules,
    origin_statements,
)
from docuai.draft.paths import DocumentPath, HeaderPath, LinePath, parse_target
from docuai.draft.precedence import PrecedenceTable, machine_draft
from docuai.draft.services import ServiceRules, load_service_rules, service_charges
from docuai.draft.slots import build_slots
from docuai.draft.supplementary import (
    SupplementaryRules,
    derive_supplementary,
    load_supplementary_rules,
)
from docuai.draft.supporting import supporting_documents
from docuai.draft.taric import CodeLookup, ConditionSet, MeasureSet, SupplementaryUnit
from docuai.draft.template import DeclarationTemplate, apply_template
from docuai.draft.upstream import mark_upstream
from docuai.draft.valuation import ExchangeRate, ValuationRules, load_valuation_rules
from docuai.draft.value import value_goods
from docuai.draft.vat import vat_base
from docuai.facts.observations import Observation


class ProjectionInputs(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    documents: tuple[DocumentInfo, ...]
    observations: tuple[Observation, ...]
    commands: tuple[Command, ...]  # in append order
    precedence: PrecedenceTable
    tolerances: Tolerances
    template: DeclarationTemplate = DeclarationTemplate()  # none unless the caller passes one
    unreadable_files: tuple[str, ...] = ()  # file names nothing could be read from (BLK-03)
    failed_files: tuple[FileFailure, ...] = ()  # readable files whose reading failed (DOC-04)
    code_lookups: tuple[CodeLookup, ...] = ()  # TARIC answers for the lines' codes
    exchange_rates: tuple[ExchangeRate, ...] = ()  # customs rates on the declaration date
    valuation_rules: ValuationRules = Field(default_factory=load_valuation_rules)
    service_rules: ServiceRules = Field(default_factory=load_service_rules)
    measures: tuple[MeasureSet, ...] = ()  # TARIC measures per code and origin
    duty_rules: DutyRules = Field(default_factory=load_duty_rules)
    origin_proof_rules: OriginProofRules = Field(default_factory=load_origin_proof_rules)
    supplementary_units: tuple[SupplementaryUnit, ...] = ()  # required unit per code
    supplementary_rules: SupplementaryRules = Field(default_factory=load_supplementary_rules)
    hs_suggestions: tuple[HsSuggestion, ...] = ()  # codes for lines without one
    measure_conditions: tuple[ConditionSet, ...] = ()  # TARIC document conditions per code
    condition_rules: ConditionRules = Field(default_factory=load_condition_rules)
    memory: CompanyMemory = CompanyMemory()  # the company's remembered terms (M4)


def project(inputs: ProjectionInputs) -> DraftState:
    commands = effective_commands(inputs.commands)
    documents, document_outcomes = resolve_documents(inputs.documents, commands)
    observations = current_observations(inputs.observations, documents, inputs.commands)
    typed = {
        path.document_id
        for c in commands
        if isinstance(c, SetDocumentType) and isinstance(path := c.path, DocumentPath)
    }
    documents = mark_upstream(documents, observations, typed)
    documents = mark_duplicates(documents, observations, inputs.documents, typed)
    slots = build_slots(observations, inputs.documents, documents, inputs.memory)
    machine = header_totals_from_lines(
        sum_partial_documents(machine_draft(slots, inputs.precedence))
    )
    machine = allocate_deductions(
        apply_template(machine, inputs.template),
        observations,
        inputs.documents,
    )
    machine = complete_codes(machine, inputs.code_lookups)
    machine = fill_suggested_codes(machine, inputs.hs_suggestions)
    machine = derive_supplementary(machine, inputs.supplementary_units, inputs.supplementary_rules)
    statements = origin_statements(observations, inputs.origin_proof_rules)
    supporting = supporting_documents(observations, inputs.documents, documents, statements)
    charges = service_charges(observations, inputs.documents, documents, inputs.service_rules)
    machine = machine.model_copy(
        update={
            "supporting_documents": supporting,
            "origin_statements": statements,
            "service_charges": charges,
        }
    )
    draft, field_outcomes = apply_commands(machine, commands)
    draft = draft.model_copy(
        update={
            "line_documents": line_documents(draft.lines, supporting, inputs.origin_proof_rules)
        }
    )
    valuation = value_goods(
        draft, inputs.exchange_rates, inputs.valuation_rules, charges, inputs.service_rules
    )
    requirements = document_requirements(
        draft, documents, inputs.measure_conditions, inputs.condition_rules
    )
    items = with_item_documents(
        group_lines(draft.lines, grouping_enabled(commands), valuation, line_currencies(draft)),
        requirements,
    )
    draft = draft.model_copy(
        update={"items": items, "valuation": valuation, "document_requirements": requirements}
    )
    draft = draft.model_copy(
        update={
            "duties": estimate_duty(draft, inputs.measures, inputs.duty_rules),
            "further_measures": further_measures(draft, inputs.measures, inputs.duty_rules),
        }
    )
    draft = draft.model_copy(update={"vat_base": vat_base(draft)})
    by_id = {outcome.command_id: outcome for outcome in (*document_outcomes, *field_outcomes)}
    outcomes = tuple(by_id[c.command_id] for c in commands if c.command_id in by_id)

    findings = run_checks(
        RULES,
        CheckInput(
            draft=draft,
            documents=documents,
            commands=outcomes,
            tolerances=inputs.tolerances,
            unreadable_files=inputs.unreadable_files,
            failed_files=inputs.failed_files,
            code_lookups=inputs.code_lookups,
            unread_values=slots.unread,
            second_readings=slots.second_readings,
        ),
    )
    findings = _mark_accepted(findings, commands)
    return DraftState(
        draft=_attach_findings(draft, findings),
        documents=documents,
        commands=outcomes,
        findings=findings,
    )


def _mark_accepted(findings: Sequence[Finding], commands: Sequence[Command]) -> tuple[Finding, ...]:
    accepted = {c.finding_id for c in commands if isinstance(c, AcceptFinding)}
    return tuple(
        f.model_copy(update={"accepted": True}) if f.finding_id in accepted else f for f in findings
    )


def _attach_findings(
    draft: ImportDeclarationDraft, findings: Sequence[Finding]
) -> ImportDeclarationDraft:
    """Record on each field the ids of the findings that target it."""
    header: dict[str, list[str]] = {}
    lines: dict[str, dict[str, list[str]]] = {}
    for finding in findings:
        for target in finding.targets:
            path = parse_target(target)
            if isinstance(path, HeaderPath):
                header.setdefault(path.field, []).append(finding.finding_id)
            elif isinstance(path, LinePath) and path.field is not None:
                fields = lines.setdefault(path.line_key, {})
                fields.setdefault(path.field, []).append(finding.finding_id)
    return draft.model_copy(
        update={
            "header": _with_ids(draft.header, header),
            "lines": tuple(
                line.model_copy(
                    update={"fields": _with_ids(line.fields, lines.get(line.line_key, {}))}
                )
                for line in draft.lines
            ),
        }
    )


def _with_ids(
    fields: Mapping[str, DraftField], ids: Mapping[str, list[str]]
) -> dict[str, DraftField]:
    return {
        name: field.model_copy(
            update={"decision": field.decision.model_copy(update={"finding_ids": tuple(ids[name])})}
        )
        if name in ids
        else field
        for name, field in fields.items()
    }
