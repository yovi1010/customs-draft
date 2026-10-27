"""Rules on the packet's documents, origin and parties (ARCHITECTURE.md §9.1, §2)."""

from collections.abc import Iterator

from docuai.checks.catalogue import CheckInput, Rule
from docuai.checks.common import KEEP_AS_IS, actions, ids
from docuai.core.validators.eori import is_eori
from docuai.draft.document_types import load_document_types
from docuai.draft.findings import CommandTemplate, Finding, Severity
from docuai.draft.taric import DocumentRequirement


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


def statement_not_a_declaration(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """ORG-03: an origin text on an invoice is not worded as an invoice declaration, so it
    is not taken as a proof of preferential origin (draft/origin_proofs.py)."""
    usable = {d.document_id for d in data.documents if d.usable}
    for statement in data.draft.origin_statements:
        if statement.declaration or statement.document_id not in usable:
            continue
        yield Finding(
            rule_id=rule.rule_id,
            severity=rule.severity,
            targets=(f"documents[{statement.document_id}]",),
            observation_ids=statement.observation_ids,
            message_key=rule.message_key,
            params={"statement": statement.text},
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


def addition_without_amount(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """INC-01: the Incoterm needs freight or insurance added, and no amount is in the packet."""
    data_ = data.tolerances.for_rule(rule.rule_id)
    incoterm = data.draft.header.get("incoterm")
    code = incoterm.value if incoterm is not None else None
    if code is None or str(code) not in data_.codes or not data.draft.lines:
        return
    if any(
        d.doc_type in data_.document_types and d.amount is not None
        for d in data.draft.supporting_documents
    ):
        return
    yield Finding(
        rule_id=rule.rule_id,
        severity=rule.severity,
        targets=("header.incoterm",),
        observation_ids=ids(incoterm),
        message_key=rule.message_key,
        params={"incoterm": str(code)},
        actions=actions("header.incoterm"),
    )


def no_readable_files(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """BLK-03: files were dropped, but nothing could be read from any of them."""
    failed = [f"{f.name} ({f.reason})" for f in data.failed_files]
    if (data.unreadable_files or failed) and not data.documents:
        yield Finding(
            rule_id=rule.rule_id,
            severity=rule.severity,
            targets=("packet",),
            message_key=rule.message_key,
            params={"files": ", ".join([*data.unreadable_files, *failed])},
        )


def files_not_read(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """DOC-04: a readable file whose OCR or splitting failed (a provider error, an
    unexpected error) while other documents were read: its documents are not in the draft."""
    if not data.failed_files or not data.documents:
        return  # nothing read at all is BLK-03
    yield Finding(
        rule_id=rule.rule_id,
        severity=rule.severity,
        targets=("packet",),
        message_key=rule.message_key,
        params={
            "count": str(len(data.failed_files)),
            "files": "; ".join(f"{f.name}: {f.reason}" for f in data.failed_files),
        },
        actions=(CommandTemplate(kind="AcceptFinding", target="packet", label_key=KEEP_AS_IS),),
    )


def documents_not_read(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """DOC-05: a document was found and typed, but reading its values failed."""
    for document in data.documents:
        if document.error is None or not document.usable:
            continue
        target = f"documents[{document.document_id}]"
        yield Finding(
            rule_id=rule.rule_id,
            severity=rule.severity,
            targets=(target,),
            message_key=rule.message_key,
            params={"type": document.doc_type, "reason": document.error},
            actions=(CommandTemplate(kind="AcceptFinding", target=target, label_key=KEEP_AS_IS),),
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


def required_document_missing(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """DOC-02: a TARIC condition requires a document that no packet document meets (§4.1).

    One finding per declaration item (on its first line), listing each unmet condition's
    options ("one of these"). It is information only when every unmet condition can also
    be met by the declarant's statement (a Y-code) or by a condition no document shows.
    """
    unmet: dict[str, list[DocumentRequirement]] = {}
    for requirement in data.draft.document_requirements:
        if not requirement.met_by:
            unmet.setdefault(requirement.line_key, []).append(requirement)
    groups = [item.line_keys for item in data.draft.items] or [(k,) for k in unmet]
    for line_keys in groups:
        found = [r for key in line_keys for r in unmet.get(key, ())]
        requirements = list({(r.condition, r.alternative): r for r in found}.values())
        if not requirements:
            continue
        line = data.draft.line(line_keys[0])
        field = line.fields.get("commodity_code") if line is not None else None
        target = f"lines[{line_keys[0]}].commodity_code"
        statement = all(r.alternative for r in requirements)
        yield Finding(
            rule_id=rule.rule_id,
            severity=Severity.INFO if statement else rule.severity,
            targets=(target,),
            observation_ids=ids(field),
            message_key=rule.message_key,
            params={
                "code": str(field.value) if field is not None and field.value else "",
                "required": "; ".join(_options(r) for r in requirements),
                "kind": "statement" if statement else "document",
            },
            actions=(CommandTemplate(kind="AcceptFinding", target=target, label_key=KEEP_AS_IS),),
        )


def _options(requirement: DocumentRequirement) -> str:
    """'Import control of organic products: C644 / Y929' (codes of one option joined by +)."""
    condition = requirement.condition
    options = " / ".join("+".join(o.documents) for o in condition.options if o.documents)
    return f"{condition.description}: {options}" if condition.description else options


def preference_without_proof(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """ORG-02: a preference is claimed, and no proof of preferential origin is for the line.

    Claimed means a preference code (DE 14 11) that needs a proof of origin, or a
    preferential duty in the estimate. A proof is for the line when it states the line's
    origin and is for the line's invoice (``line_documents``, draft/origin_proofs.py), e.g.
    an invoice declaration printed on it. An A.TR proves free circulation, not origin.
    """
    data_ = data.tolerances.for_rule(rule.rule_id)
    proven = {d.line_key for d in data.draft.line_documents if d.doc_type in data_.document_types}
    duties = {d.line_key: d for d in data.draft.duties}
    for line in data.draft.lines:
        if line.line_key in proven:
            continue
        field = line.fields.get("preference")
        duty = duties.get(line.line_key)
        if field is not None and field.value is not None:
            claimed = str(field.value) if str(field.value) in data_.codes else None
        elif duty is not None and duty.preference and duty.measure_type in data_.measure_types:
            claimed = f"{duty.measure_type} {duty.description}"
        else:
            claimed = None
        if claimed is None:
            continue
        target = f"lines[{line.line_key}].preference"
        yield Finding(
            rule_id=rule.rule_id,
            severity=rule.severity,
            targets=(target,),
            observation_ids=ids(field),
            message_key=rule.message_key,
            params={"preference": claimed},
            actions=actions(target),
        )
