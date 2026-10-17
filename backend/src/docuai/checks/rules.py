"""Initial rules: MASS-02, VAL-01, CMD-01, CMD-02 (ARCHITECTURE.md §9.1)."""

from collections.abc import Iterator
from decimal import Decimal

from docuai.checks.catalogue import CheckInput, Rule
from docuai.draft.document_types import load_document_types
from docuai.draft.findings import CommandTemplate, Finding, Severity
from docuai.draft.model import DraftField, OutcomeStatus

ENTER_VALUE = "workspace.action.enter_value"
KEEP_AS_IS = "workspace.action.keep_as_is"
USE_DOCUMENT_VALUE = "workspace.action.use_document_value"


def _decimal(field: DraftField | None) -> Decimal | None:
    return field.value if field is not None and isinstance(field.value, Decimal) else None


def _ids(*fields: DraftField | None) -> tuple[str, ...]:
    return tuple(
        oid
        for field in fields
        if field
        for c in field.decision.candidates
        for oid in c.observation_ids
    )


def _actions(target: str) -> tuple[CommandTemplate, ...]:
    return (
        CommandTemplate(kind="SetValue", target=target, label_key=ENTER_VALUE),
        CommandTemplate(kind="AcceptFinding", target=target, label_key=KEEP_AS_IS),
    )


def net_exceeds_gross(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """MASS-02: net mass greater than gross mass, per line and for the total."""
    tolerance = data.tolerances.for_rule(rule.rule_id)
    for line in data.draft.lines:
        net, gross = line.fields.get("net_mass_kg"), line.fields.get("gross_mass_kg")
        net_kg, gross_kg = _decimal(net), _decimal(gross)
        if net_kg is not None and gross_kg is not None and net_kg - gross_kg > tolerance.absolute:
            target = f"lines[{line.line_key}].net_mass_kg"
            yield Finding(
                rule_id=rule.rule_id,
                severity=rule.severity,
                targets=(target, f"lines[{line.line_key}].gross_mass_kg"),
                observation_ids=_ids(net, gross),
                message_key=rule.message_key,
                params={"net": str(net_kg), "gross": str(gross_kg)},
                actions=_actions(target),
            )
    nets = [_decimal(line.fields.get("net_mass_kg")) for line in data.draft.lines]
    header_gross = data.draft.header.get("gross_mass_kg")
    gross_kg = _decimal(header_gross)
    if gross_kg is None or not nets or any(n is None for n in nets):
        return
    total_net = sum((n for n in nets if n is not None), Decimal(0))
    if total_net - gross_kg > tolerance.absolute:
        yield Finding(
            rule_id=rule.rule_id,
            severity=rule.severity,
            targets=("header.gross_mass_kg",),
            observation_ids=_ids(header_gross),
            message_key=rule.message_key,
            params={"net": str(total_net), "gross": str(gross_kg)},
            actions=_actions("header.gross_mass_kg"),
        )


def line_amounts_vs_total(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """VAL-01: the sum of line amounts differs from the invoice total."""
    total_field = data.draft.header.get("invoice_total")
    total = _decimal(total_field)
    amounts = [_decimal(line.fields.get("amount")) for line in data.draft.lines]
    if total is None or not amounts or any(a is None for a in amounts):
        return
    line_sum = sum((a for a in amounts if a is not None), Decimal(0))
    if data.tolerances.for_rule(rule.rule_id).allows(line_sum, total):
        return
    currency = data.draft.header.get("invoice_currency")
    yield Finding(
        rule_id=rule.rule_id,
        severity=rule.severity,
        targets=("header.invoice_total",),
        observation_ids=_ids(total_field),
        message_key=rule.message_key,
        params={
            "sum": str(line_sum),
            "total": str(total),
            "difference": str(line_sum - total),
            "currency": str(currency.value) if currency and currency.value else "",
        },
        actions=_actions("header.invoice_total"),
        impact=abs(line_sum - total),
    )


def orphaned_commands(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """CMD-01: a command whose target no longer exists. The command is kept."""
    for outcome in data.commands:
        if outcome.status is OutcomeStatus.ORPHANED:
            yield Finding(
                rule_id=rule.rule_id,
                severity=rule.severity,
                targets=(outcome.target,),
                message_key=rule.message_key,
                params={"command_id": outcome.command_id, "before": outcome.before or ""},
                actions=(
                    CommandTemplate(
                        kind="AcceptFinding", target=outcome.target, label_key=KEEP_AS_IS
                    ),
                ),
            )


def stale_edits(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """CMD-02: "you set X; the document now reads Y". The user's value stays applied."""
    for outcome in data.commands:
        if outcome.stale:
            now = "" if outcome.machine_value is None else str(outcome.machine_value)
            yield Finding(
                rule_id=rule.rule_id,
                severity=rule.severity,
                targets=(outcome.target,),
                message_key=rule.message_key,
                params={
                    "command_id": outcome.command_id,
                    "before": outcome.before or "",
                    "now": now,
                },
                actions=(
                    CommandTemplate(
                        kind="Revert",
                        target=outcome.target,
                        payload={"reverted_command_id": outcome.command_id},
                        label_key=USE_DOCUMENT_VALUE,
                    ),
                    CommandTemplate(
                        kind="AcceptFinding", target=outcome.target, label_key=KEEP_AS_IS
                    ),
                ),
            )


def no_invoice(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """BLK-01: documents were read, but none of them is invoice-like (ARCHITECTURE.md §2)."""
    usable = [d for d in data.documents if d.usable]
    if not usable:
        return  # nothing read yet, or nothing readable: not this blocker
    types = load_document_types()
    if not any(types.invoice_like(d.doc_type) for d in usable):
        yield Finding(
            rule_id=rule.rule_id,
            severity=rule.severity,
            targets=("packet",),
            message_key=rule.message_key,
            params={"documents": str(len(usable))},
        )


def upstream_invoices(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """DOC-03: an invoice for an earlier purchase in the chain is not used (draft/upstream.py)."""
    for document in data.documents:
        if document.upstream_of is not None and not document.excluded:
            yield Finding(
                rule_id=rule.rule_id,
                severity=rule.severity,
                targets=(f"documents[{document.document_id}]",),
                message_key=rule.message_key,
                params={},
            )


_MASS_FIELDS = ("row.net_mass_kg", "row.gross_mass_kg", "header.gross_mass_kg")
_VALUE_FIELDS = ("row.amount", "header.invoice_total")

RULES: tuple[Rule, ...] = (
    Rule("BLK-01", Severity.BLOCKER, (), no_invoice),
    Rule("MASS-02", Severity.DECISION, _MASS_FIELDS, net_exceeds_gross),
    Rule("VAL-01", Severity.DECISION, _VALUE_FIELDS, line_amounts_vs_total),
    Rule("CMD-01", Severity.DECISION, (), orphaned_commands),
    Rule("CMD-02", Severity.DECISION, (), stale_edits),
    Rule("DOC-03", Severity.INFO, (), upstream_invoices),
)
