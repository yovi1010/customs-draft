"""Rules on the packet's documents, origin and parties (ARCHITECTURE.md §9.1, §2)."""

from collections.abc import Iterator

from docuai.checks.catalogue import CheckInput, Rule
from docuai.checks.common import actions, ids
from docuai.core.validators.eori import is_eori
from docuai.draft.document_types import load_document_types
from docuai.draft.findings import Finding


def no_transport_document(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """DOC-01: the packet has goods lines but no transport document."""
    transport = data.tolerances.for_rule(rule.rule_id).document_types
    usable = [d for d in data.documents if d.usable]
    if not data.draft.lines or any(d.doc_type in transport for d in usable):
        return
    yield Finding(
        rule_id=rule.rule_id,
        severity=rule.severity,
        targets=("packet",),
        message_key=rule.message_key,
    )


def origin_disagrees_with_proof(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """ORG-01: a line's origin on the proof of origin differs from the invoice's."""
    proofs = data.tolerances.for_rule(rule.rule_id).document_types
    for line in data.draft.lines:
        field = line.fields.get("origin")
        if field is None:
            continue
        proof = {str(c.value) for c in field.decision.candidates if c.doc_type in proofs}
        other = {str(c.value) for c in field.decision.candidates if c.doc_type not in proofs}
        if proof and other and proof != other:
            target = f"lines[{line.line_key}].origin"
            yield Finding(
                rule_id=rule.rule_id,
                severity=rule.severity,
                targets=(target,),
                observation_ids=ids(field),
                message_key=rule.message_key,
                params={"proof": ", ".join(sorted(proof)), "invoice": ", ".join(sorted(other))},
                actions=actions(target),
            )


def eori_missing_or_malformed(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """PTY-01: the declarant's or importer's EORI is missing or not an EORI number."""
    for name in ("declarant_eori", "importer_eori"):
        field = data.draft.header.get(name)
        value = field.value if field is not None else None
        if value is not None and is_eori(str(value)):
            continue
        target = f"header.{name}"
        yield Finding(
            rule_id=rule.rule_id,
            severity=rule.severity,
            targets=(target,),
            message_key=rule.message_key,
            params={"field": name, "value": "" if value is None else str(value)},
            actions=actions(target),
        )


def no_goods_lines(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """BLK-02: an invoice-like document was read, but no goods line came out of it."""
    types = load_document_types()
    invoices = [d for d in data.documents if d.usable and types.invoice_like(d.doc_type)]
    if invoices and not data.draft.lines:
        yield Finding(
            rule_id=rule.rule_id,
            severity=rule.severity,
            targets=("packet",),
            message_key=rule.message_key,
            params={"documents": str(len(invoices))},
        )
