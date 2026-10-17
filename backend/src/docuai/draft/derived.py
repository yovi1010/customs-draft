"""Projection step 6: derived values (ARCHITECTURE.md §7). Pure; code decides.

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
from docuai.draft.model import ChosenBy, DraftField, FieldStatus, GoodsLine, ImportDeclarationDraft
from docuai.draft.slots import normalize_value
from docuai.facts.observations import Observation

CENT = Decimal("0.01")
DEDUCTION_RULE = "derived:invoice_deduction_allocated"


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
