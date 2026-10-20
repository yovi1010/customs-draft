"""Projection step 6: derived values (ARCHITECTURE.md §7). Pure; code decides.

Shipment totals over several documents: when the documents that rank first for the
gross mass are partial (one per container: none of them alone covers the lines' net
mass), the header gross mass and package count are their sum, not one of them. A header
total no document gives is the sum of the lines when every line has the value.

Invoice-level deductions (discount, rebate, credit note) printed on a line-driver
document lower the item price of that document's lines, allocated in proportion to the
line amounts and rounded to the cent (the last line takes the remainder). The printed
row amount stays the field's candidate; the field becomes derived, with status "check".
This runs on the machine draft, before commands, so a user's edit always wins.
"""

from collections.abc import Iterable, Sequence
from decimal import ROUND_HALF_UP, Decimal

from docuai.draft.documents import DocumentInfo
from docuai.draft.field_keys import ValueKind
from docuai.draft.hs import HsSuggestion
from docuai.draft.model import (
    Candidate,
    ChosenBy,
    DraftField,
    FieldDecision,
    FieldStatus,
    GoodsLine,
    ImportDeclarationDraft,
)
from docuai.draft.slots import normalize_value
from docuai.draft.taric import CodeLookup
from docuai.facts.observations import Observation

CENT = Decimal("0.01")
DEDUCTION_RULE = "derived:invoice_deduction_allocated"
SUM_RULE = "derived:sum_over_partial_documents"
LINES_RULE = "derived:sum_of_lines"
SUMMED_HEADER_FIELDS = ("gross_mass_kg", "packages_count")


def allocate_deductions(
    draft: ImportDeclarationDraft,
    observations: Iterable[Observation],
    documents: Iterable[DocumentInfo],
) -> ImportDeclarationDraft:
    deductions = _deductions(observations, documents)
    if not deductions:
        return draft
    lines = list(draft.lines)
    for document_id, deduction in deductions.items():
        indices = [i for i, line in enumerate(lines) if line.source_document_id == document_id]
        amounts = [_amount(lines[i]) for i in indices]
        known = [a for a in amounts if a is not None]
        total = sum(known, Decimal(0))
        if not indices or len(known) != len(amounts) or total <= 0 or deduction >= total:
            continue  # nothing to allocate over; VAL-01 reports the difference
        for i, share in zip(indices, allocate(deduction, known), strict=True):
            lines[i] = _lowered(lines[i], share)
    return draft.model_copy(update={"lines": tuple(lines)})


def allocate(amount: Decimal, weights: Sequence[Decimal]) -> list[Decimal]:
    """Split ``amount`` over ``weights`` proportionally; the shares add up exactly."""
    total = sum(weights, Decimal(0))
    shares = [(amount * w / total).quantize(CENT, ROUND_HALF_UP) for w in weights[:-1]]
    return [*shares, amount - sum(shares, Decimal(0))]


def _deductions(
    observations: Iterable[Observation], documents: Iterable[DocumentInfo]
) -> dict[str, Decimal]:
    separators = {document.document_id: document.decimal_separator for document in documents}
    found: dict[str, Decimal] = {}
    for observation in observations:
        document_id = observation.source.document_id
        if observation.field_key != "adjustment.deduction" or document_id not in separators:
            continue
        value = normalize_value(ValueKind.AMOUNT, observation.raw_value, separators[document_id])
        if isinstance(value, Decimal) and value:
            found[document_id] = found.get(document_id, Decimal(0)) + abs(value)
    return found


def _amount(line: GoodsLine) -> Decimal | None:
    field = line.fields.get("amount")
    return field.value if field is not None and isinstance(field.value, Decimal) else None


def _lowered(line: GoodsLine, share: Decimal) -> GoodsLine:
    field = line.fields["amount"]
    value = field.value if isinstance(field.value, Decimal) else Decimal(0)
    status = FieldStatus.DECISION if field.status is FieldStatus.DECISION else FieldStatus.CHECK
    derived = DraftField(
        value=value - share,
        status=status,
        decision=field.decision.model_copy(
            update={"chosen_by": ChosenBy.DERIVED, "rule": DEDUCTION_RULE}
        ),
    )
    return line.model_copy(update={"fields": {**line.fields, "amount": derived}})


def sum_partial_documents(draft: ImportDeclarationDraft) -> ImportDeclarationDraft:
    gross = draft.header.get("gross_mass_kg")
    nets = [_value(line.fields.get("net_mass_kg")) for line in draft.lines]
    if gross is None or not gross.decision.candidates or not nets or None in nets:
        return draft
    doc_type = gross.decision.candidates[0].doc_type
    parts = _per_document(gross.decision.candidates, doc_type)
    net_total = sum((n for n in nets if n is not None), Decimal(0))
    if len(parts) < 2 or max(parts.values()) >= net_total:
        return draft  # one document covers the goods: it is the total, not a part
    header = dict(draft.header)
    for name in SUMMED_HEADER_FIELDS:
        field = header.get(name)
        values = _per_document(field.decision.candidates, doc_type) if field else {}
        if field is None or set(values) != set(parts) or field.status is FieldStatus.EDITED:
            continue
        header[name] = DraftField(
            value=sum(values.values(), Decimal(0)),
            status=FieldStatus.CHECK,
            decision=field.decision.model_copy(
                update={"chosen_by": ChosenBy.DERIVED, "rule": SUM_RULE}
            ),
        )
    return draft.model_copy(update={"header": header})


def _per_document(candidates: Sequence[Candidate], doc_type: str) -> dict[str, Decimal]:
    """The first value of each document of this type, in precedence order."""
    found: dict[str, Decimal] = {}
    for candidate in candidates:
        if candidate.doc_type == doc_type and isinstance(candidate.value, Decimal):
            found.setdefault(candidate.document_id, candidate.value)
    return found


def _value(field: DraftField | None) -> Decimal | None:
    return field.value if field is not None and isinstance(field.value, Decimal) else None


def header_totals_from_lines(draft: ImportDeclarationDraft) -> ImportDeclarationDraft:
    header = dict(draft.header)
    for name in SUMMED_HEADER_FIELDS:
        field = header.get(name)
        values = [_value(line.fields.get(name)) for line in draft.lines]
        if (field is not None and field.value is not None) or not values or None in values:
            continue
        header[name] = DraftField(
            value=sum((v for v in values if v is not None), Decimal(0)),
            status=FieldStatus.CHECK,
            decision=FieldDecision(chosen_by=ChosenBy.DERIVED, rule=LINES_RULE),
        )
    return draft.model_copy(update={"header": header})


TARIC_RULE = "derived:taric_completion"
SUGGESTION_RULE = "suggestion:hs"


def complete_codes(
    draft: ImportDeclarationDraft, lookups: Sequence[CodeLookup]
) -> ImportDeclarationDraft:
    """A printed code that TARIC completes to exactly one declarable code takes it ("check").

    The printed code stays the field's candidate, so the source is still shown; a code
    with several possible completions is left as printed and raises HS-02 instead.
    """
    by_printed = {lookup.printed: lookup for lookup in lookups}
    lines = []
    for line in draft.lines:
        field = line.fields.get("commodity_code")
        printed = _digits(field.value) if field is not None else ""
        lookup = by_printed.get(printed)
        if field is None or lookup is None or lookup.status != "completed" or not lookup.code:
            lines.append(line)
            continue
        completed = DraftField(
            value=lookup.code,
            status=FieldStatus.CHECK,
            decision=field.decision.model_copy(
                update={"chosen_by": ChosenBy.DERIVED, "rule": TARIC_RULE}
            ),
        )
        lines.append(
            line.model_copy(update={"fields": {**line.fields, "commodity_code": completed}})
        )
    return draft.model_copy(update={"lines": tuple(lines)})


def _digits(value: str | Decimal | None) -> str:
    return "".join(ch for ch in str(value or "") if ch.isdigit())


def fill_suggested_codes(
    draft: ImportDeclarationDraft, suggestions: Sequence[HsSuggestion]
) -> ImportDeclarationDraft:
    """A line without a commodity code takes the first HS suggestion, for checking; so does
    a line whose printed code is incomplete, when every suggestion continues it (its
    completions ranked, HS-02). The printed code stays the field's candidate.

    The suggestions stay on the draft, so the inspector can offer the alternatives.
    """
    by_line = {s.line_key: s.codes for s in suggestions if s.codes}
    lines = []
    for line in draft.lines:
        field = line.fields.get("commodity_code")
        codes = by_line.get(line.line_key)
        printed = _digits(field.value) if field is not None else ""
        ranks_printed = 0 < len(printed) < 10 and all(
            c.code.startswith(printed) for c in codes or ()
        )
        if codes is None or (printed and not ranks_printed):
            lines.append(line)
            continue
        candidates = field.decision.candidates if field is not None else ()
        suggested = DraftField(
            value=codes[0].code,
            status=FieldStatus.CHECK,
            decision=FieldDecision(
                candidates=candidates, chosen_by=ChosenBy.SUGGESTION, rule=SUGGESTION_RULE
            ),
        )
        lines.append(
            line.model_copy(update={"fields": {**line.fields, "commodity_code": suggested}})
        )
    return draft.model_copy(update={"lines": tuple(lines), "hs_suggestions": tuple(suggestions)})
