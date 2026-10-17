"""Coherence rules on masses, packages and values (ARCHITECTURE.md §9.1).

Cross-document rules compare one value per document type: documents of one type that
are parts of the shipment (one packing list per container) are added up first. Which
types take part is rule data (``document_types`` in tolerances.yaml).
"""

from collections.abc import Iterator, Sequence
from decimal import Decimal

from docuai.checks.catalogue import CheckInput, Rule
from docuai.checks.common import actions, decimal, ids
from docuai.draft.findings import Finding
from docuai.draft.model import Candidate, DraftField, FieldValue


def per_document_type(
    field: DraftField | None, document_types: Sequence[str]
) -> dict[str, Decimal]:
    """One value per listed document type: the sum of its documents' first values."""
    if field is None:
        return {}
    per_document: dict[str, tuple[str, Decimal]] = {}
    for candidate in field.decision.candidates:
        if candidate.doc_type in document_types and isinstance(candidate.value, Decimal):
            per_document.setdefault(candidate.document_id, (candidate.doc_type, candidate.value))
    totals: dict[str, Decimal] = {}
    for doc_type, value in per_document.values():
        totals[doc_type] = totals.get(doc_type, Decimal(0)) + value
    return totals


def _disagreement(rule: Rule, data: CheckInput, name: str) -> Iterator[Finding]:
    tolerance = data.tolerances.for_rule(rule.rule_id)
    field = data.draft.header.get(name)
    totals = per_document_type(field, tolerance.document_types)
    if len(totals) < 2:
        return
    low, high = min(totals.values()), max(totals.values())
    if tolerance.allows(low, high):
        return
    target = f"header.{name}"
    yield Finding(
        rule_id=rule.rule_id,
        severity=rule.severity,
        targets=(target,),
        observation_ids=ids(field),
        message_key=rule.message_key,
        params={"values": ", ".join(f"{t}: {v}" for t, v in totals.items())},
        actions=actions(target),
        impact=high - low,
    )


def packages_disagree(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """PKG-01: package count differs across packing list / CMR / B/L, for the same kind.

    Counts of different kinds are different slots (§6.3): 8 pallets of 1012 bags is no
    conflict. A document whose package kind isn't known is not compared.
    """
    tolerance = data.tolerances.for_rule(rule.rule_id)
    field = data.draft.header.get("packages_count")
    kinds = _first_per_document(data.draft.header.get("packages_kind"))
    counts = _first_per_document(field)
    by_kind: dict[str, dict[str, Decimal]] = {}
    for document_id, (doc_type, count) in counts.items():
        known = kinds.get(document_id)
        if doc_type in tolerance.document_types and known and isinstance(count, Decimal):
            totals = by_kind.setdefault(str(known[1]), {})
            totals[doc_type] = totals.get(doc_type, Decimal(0)) + count
    for kind, totals in sorted(by_kind.items()):
        low, high = min(totals.values()), max(totals.values())
        if len(totals) < 2 or tolerance.allows(low, high):
            continue
        yield Finding(
            rule_id=rule.rule_id,
            severity=rule.severity,
            targets=("header.packages_count",),
            observation_ids=ids(field),
            message_key=rule.message_key,
            params={"values": ", ".join(f"{t}: {v} {kind}" for t, v in totals.items())},
            actions=actions("header.packages_count"),
            impact=high - low,
        )
        return


def _first_per_document(field: DraftField | None) -> dict[str, tuple[str, FieldValue | None]]:
    found: dict[str, tuple[str, FieldValue | None]] = {}
    for candidate in field.decision.candidates if field else ():
        found.setdefault(candidate.document_id, (candidate.doc_type, candidate.value))
    return found


def gross_mass_disagrees(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """MASS-01: gross mass differs across documents beyond the tolerance (2%)."""
    yield from _disagreement(rule, data, "gross_mass_kg")


def package_kind_missing(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """PKG-02: no package kind that maps to CL017 (an unmappable kind gives no candidate)."""
    if not data.draft.lines or data.draft.header.get("packages_kind", DraftField()).value:
        return
    yield Finding(
        rule_id=rule.rule_id,
        severity=rule.severity,
        targets=("header.packages_kind",),
        message_key=rule.message_key,
        actions=actions("header.packages_kind"),
    )


def line_gross_vs_header(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """MASS-03: Σ line gross mass differs from the header gross mass (BG rule RBG022)."""
    header = data.draft.header.get("gross_mass_kg")
    total = decimal(header)
    grosses = [decimal(line.fields.get("gross_mass_kg")) for line in data.draft.lines]
    if total is None or not grosses or None in grosses:
        return
    line_sum = sum((g for g in grosses if g is not None), Decimal(0))
    if data.tolerances.for_rule(rule.rule_id).allows(line_sum, total):
        return
    yield Finding(
        rule_id=rule.rule_id,
        severity=rule.severity,
        targets=("header.gross_mass_kg",),
        observation_ids=ids(header),
        message_key=rule.message_key,
        params={"sum": str(line_sum), "gross": str(total)},
        actions=actions("header.gross_mass_kg"),
        impact=abs(line_sum - total),
    )


def currencies_differ(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """VAL-02: the invoice-like documents state different currencies."""
    field = data.draft.header.get("invoice_currency")
    if field is None:
        return
    found = _distinct(
        field.decision.candidates, data.tolerances.for_rule(rule.rule_id).document_types
    )
    if len(found) < 2:
        return
    yield Finding(
        rule_id=rule.rule_id,
        severity=rule.severity,
        targets=("header.invoice_currency",),
        observation_ids=ids(field),
        message_key=rule.message_key,
        params={"currencies": ", ".join(sorted(found))},
        actions=actions("header.invoice_currency"),
    )


def rows_without_match(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """LINE-01: a line no packing-list row describes, and packing-list rows no line took."""
    types = data.tolerances.for_rule(rule.rule_id).document_types
    present = {d.doc_type for d in data.documents if d.usable and d.doc_type in types}
    if not present or not data.draft.lines:
        return
    for line in data.draft.lines:
        if not any(row.doc_type in present for row in line.matched_rows):
            yield Finding(
                rule_id=rule.rule_id,
                severity=rule.severity,
                targets=(f"lines[{line.line_key}]",),
                message_key=rule.message_key,
                params={"side": "line", "document": ", ".join(sorted(present))},
            )
    left: dict[str, list[str]] = {}
    for row in data.draft.unmatched_rows:
        if row.doc_type in present:
            left.setdefault(row.document_id, []).append(row.description or "")
    for document_id, descriptions in left.items():
        yield Finding(
            rule_id=rule.rule_id,
            severity=rule.severity,
            targets=(f"documents[{document_id}]",),
            message_key=rule.message_key,
            params={"side": "rows", "rows": "; ".join(descriptions)},
        )


def _distinct(candidates: Sequence[Candidate], document_types: Sequence[str]) -> set[str]:
    return {str(c.value) for c in candidates if c.doc_type in document_types}
