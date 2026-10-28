"""The rule catalogue (ARCHITECTURE.md §9.1): the registry and the first rules.

Coherence rules live in checks/coherence.py, document and party rules in checks/documents.py.
"""

from collections.abc import Iterator
from decimal import Decimal

from docuai.checks.catalogue import CheckInput, Rule
from docuai.checks.citations import (
    number_reads_two_ways,
    readings_differ,
    value_not_on_cited_line,
)
from docuai.checks.coherence import (
    currencies_differ,
    gross_mass_disagrees,
    line_gross_vs_header,
    package_kind_missing,
    packages_disagree,
    rows_without_match,
)
from docuai.checks.common import (
    KEEP_AS_IS,
    USE_BOTH,
    USE_DOCUMENT_VALUE,
    actions,
    decimal,
    ids,
)
from docuai.checks.documents import (
    addition_without_amount,
    documents_not_read,
    eori_missing_or_malformed,
    files_not_read,
    no_goods_lines,
    no_readable_files,
    no_transport_document,
    origin_disagrees_with_proof,
    preference_without_proof,
    required_document_missing,
    statement_not_a_declaration,
)
from docuai.checks.plausibility import gross_mass_implausible, packages_implausible
from docuai.checks.services import place_unknown, route_across_entry
from docuai.checks.tariff import (
    code_incomplete,
    code_missing,
    code_not_valid,
    further_duties,
    rate_missing,
    supplementary_missing,
    taric_not_consulted,
)
from docuai.checks.units import mass_unit_unread
from docuai.draft.currency import invoice_totals, line_currencies
from docuai.draft.document_types import load_document_types
from docuai.draft.findings import CommandTemplate, Finding, Severity
from docuai.draft.model import OutcomeStatus, UpstreamKind


def net_exceeds_gross(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """MASS-02: net mass greater than gross mass, per line and for the total."""
    tolerance = data.tolerances.for_rule(rule.rule_id)
    for line in data.draft.lines:
        net, gross = line.fields.get("net_mass_kg"), line.fields.get("gross_mass_kg")
        net_kg, gross_kg = decimal(net), decimal(gross)
        if net_kg is not None and gross_kg is not None and net_kg - gross_kg > tolerance.absolute:
            target = f"lines[{line.line_key}].net_mass_kg"
            yield Finding(
                rule_id=rule.rule_id,
                severity=rule.severity,
                targets=(target, f"lines[{line.line_key}].gross_mass_kg"),
                observation_ids=ids(net, gross),
                message_key=rule.message_key,
                params={"net": str(net_kg), "gross": str(gross_kg)},
                actions=actions(target),
            )
    nets = [decimal(line.fields.get("net_mass_kg")) for line in data.draft.lines]
    header_gross = data.draft.header.get("gross_mass_kg")
    gross_kg = decimal(header_gross)
    if gross_kg is None or not nets or any(n is None for n in nets):
        return
    total_net = sum((n for n in nets if n is not None), Decimal(0))
    if total_net - gross_kg > tolerance.absolute:
        yield Finding(
            rule_id=rule.rule_id,
            severity=rule.severity,
            targets=("header.gross_mass_kg",),
            observation_ids=ids(header_gross),
            message_key=rule.message_key,
            params={"net": str(total_net), "gross": str(gross_kg)},
            actions=actions("header.gross_mass_kg"),
        )


def line_amounts_vs_total(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """VAL-01: the sum of line amounts differs from the invoice total.

    With several invoices that each print a total, each invoice's lines are compared with
    its own total, in its own currency; otherwise all lines with the header total.
    """
    lines = data.draft.lines
    sources = list(dict.fromkeys(ln.source_document_id for ln in lines if ln.source_document_id))
    totals = invoice_totals(data.draft)
    if len(sources) > 1 and all(s in totals for s in sources):
        currencies = line_currencies(data.draft)
        for source in sources:
            own = [ln for ln in lines if ln.source_document_id == source]
            total, observation_ids = totals[source]
            yield from _compare(
                rule,
                data,
                [decimal(ln.fields.get("amount")) for ln in own],
                total,
                currencies.get(own[0].line_key) or "",
                (f"documents[{source}]", "header.invoice_total"),
                observation_ids,
            )
        return
    total_field = data.draft.header.get("invoice_total")
    header_total = decimal(total_field)
    if header_total is None:
        return
    currency = data.draft.header.get("invoice_currency")
    yield from _compare(
        rule,
        data,
        [decimal(ln.fields.get("amount")) for ln in lines],
        header_total,
        str(currency.value) if currency and currency.value else "",
        ("header.invoice_total",),
        ids(total_field),
    )


def _compare(
    rule: Rule,
    data: CheckInput,
    amounts: list[Decimal | None],
    total: Decimal,
    currency: str,
    targets: tuple[str, ...],
    observation_ids: tuple[str, ...],
) -> Iterator[Finding]:
    if not amounts or any(a is None for a in amounts):
        return
    line_sum = sum((a for a in amounts if a is not None), Decimal(0))
    if data.tolerances.for_rule(rule.rule_id).allows(line_sum, total):
        return
    yield Finding(
        rule_id=rule.rule_id,
        severity=rule.severity,
        targets=targets,
        observation_ids=observation_ids,
        message_key=rule.message_key,
        params={
            "sum": str(line_sum),
            "total": str(total),
            "difference": str(line_sum - total),
            "currency": currency,
        },
        actions=(
            actions(targets[0])
            if targets[0].startswith("header.")
            else (CommandTemplate(kind="AcceptFinding", target=targets[0], label_key=KEEP_AS_IS),)
        ),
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
    """DOC-03: a document of an earlier purchase or leg is not used (draft/upstream.py)."""
    for document in data.documents:
        if document.upstream_of is not None and not document.excluded:
            kind = document.upstream_kind or UpstreamKind.PURCHASE
            yield Finding(
                rule_id=rule.rule_id,
                severity=rule.severity,
                targets=(f"documents[{document.document_id}]",),
                message_key=rule.message_key,
                params={"kind": kind.value},
            )


def duplicate_documents(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """DOC-06: the same document twice (one is not used), or two of a type share a number."""
    for document in data.documents:
        twin = document.duplicate_of or document.same_number_as
        if twin is None or document.excluded:
            continue
        target = f"documents[{document.document_id}]"
        keep = CommandTemplate(kind="AcceptFinding", target=target, label_key=KEEP_AS_IS)
        use_both = CommandTemplate(
            kind="SetDocumentType",
            target=f"{target}.type",
            payload={"doc_type": document.doc_type},
            label_key=USE_BOTH,
        )
        duplicate = document.duplicate_of is not None
        yield Finding(
            rule_id=rule.rule_id,
            severity=rule.severity,
            targets=(target,),
            message_key=rule.message_key,
            params={"kind": "duplicate" if duplicate else "number", "type": document.doc_type},
            actions=(use_both, keep) if duplicate else (keep,),
        )


_MASS_FIELDS = ("row.net_mass_kg", "row.gross_mass_kg", "header.gross_mass_kg")
_VALUE_FIELDS = ("row.amount", "header.invoice_total")
_GROSS_FIELDS = ("row.gross_mass_kg", "header.gross_mass_kg")
_EORI_FIELDS = ("header.declarant_eori", "header.importer_eori")

RULES: tuple[Rule, ...] = (
    Rule("BLK-01", Severity.BLOCKER, (), no_invoice),
    Rule("MASS-02", Severity.DECISION, _MASS_FIELDS, net_exceeds_gross),
    Rule("VAL-01", Severity.DECISION, _VALUE_FIELDS, line_amounts_vs_total),
    Rule("CMD-01", Severity.DECISION, (), orphaned_commands),
    Rule("CMD-02", Severity.DECISION, (), stale_edits),
    Rule("DOC-03", Severity.INFO, (), upstream_invoices),
    Rule("DOC-06", Severity.DECISION, (), duplicate_documents),
    Rule("BLK-02", Severity.BLOCKER, (), no_goods_lines),
    Rule("PKG-01", Severity.DECISION, ("header.packages_count",), packages_disagree),
    Rule("PKG-02", Severity.CHECK, ("header.packages_kind",), package_kind_missing),
    Rule("MASS-01", Severity.DECISION, ("header.gross_mass_kg",), gross_mass_disagrees),
    Rule(
        "MASS-03",
        Severity.CHECK,
        ("row.gross_mass_kg", "header.gross_mass_kg"),
        line_gross_vs_header,
    ),
    Rule("VAL-02", Severity.DECISION, ("header.invoice_currency",), currencies_differ),
    Rule("DOC-01", Severity.CHECK, (), no_transport_document),
    Rule("ORG-01", Severity.DECISION, ("row.origin",), origin_disagrees_with_proof),
    Rule("ORG-02", Severity.CHECK, ("row.preference",), preference_without_proof),
    Rule("ORG-03", Severity.INFO, (), statement_not_a_declaration),
    Rule("DOC-02", Severity.CHECK, ("row.commodity_code",), required_document_missing),
    Rule(
        "PTY-01",
        Severity.CHECK,
        ("header.declarant_eori", "header.importer_eori"),
        eori_missing_or_malformed,
    ),
    Rule("INC-01", Severity.CHECK, ("header.incoterm",), addition_without_amount),
    Rule("SVC-01", Severity.CHECK, ("header.invoice_total",), route_across_entry),
    Rule("SVC-02", Severity.CHECK, ("header.invoice_total",), place_unknown),
    Rule("LINE-01", Severity.CHECK, (), rows_without_match),
    Rule("BLK-03", Severity.BLOCKER, (), no_readable_files),
    Rule("DOC-04", Severity.DECISION, (), files_not_read),
    Rule("DOC-05", Severity.DECISION, (), documents_not_read),
    Rule("HS-00", Severity.DECISION, ("row.commodity_code",), code_missing),
    Rule("HS-01", Severity.DECISION, ("row.commodity_code",), code_not_valid),
    Rule("HS-02", Severity.DECISION, ("row.commodity_code",), code_incomplete),
    Rule("HS-03", Severity.INFO, ("row.commodity_code",), taric_not_consulted),
    Rule("VAL-03", Severity.CHECK, ("header.invoice_currency",), rate_missing),
    Rule("SUP-01", Severity.DECISION, ("row.supplementary_units",), supplementary_missing),
    Rule("DUTY-01", Severity.INFO, ("row.commodity_code", "row.origin"), further_duties),
    Rule("CIT-01", Severity.CHECK, (), value_not_on_cited_line),
    Rule("NUM-01", Severity.CHECK, (), number_reads_two_ways),
    Rule("READ-01", Severity.CHECK, (), readings_differ),
    Rule("MASS-04", Severity.CHECK, _MASS_FIELDS, mass_unit_unread),
    Rule("MASS-05", Severity.CHECK, ("header.gross_mass_kg",), gross_mass_implausible),
    Rule("PKG-03", Severity.CHECK, ("header.packages_count",), packages_implausible),
)
