"""The currency of each goods line and the total of each invoice, for multi-invoice packets.

A line is priced in the currency its own invoice states. A line whose invoice states none
(or a manual line) is in the header currency when that is settled: every invoice-like
document states the same one, or none states any. A user's edit of the header currency
applies to every line. A line whose currency can't be told (its invoice states two, or it
states none and the invoices disagree) gets None: the customs value is then not computed,
rather than mixing currencies (VAL-02 asks which one is right).
"""

from collections.abc import Mapping
from decimal import Decimal

from docuai.draft.model import DraftField, FieldStatus, ImportDeclarationDraft


def line_currencies(draft: ImportDeclarationDraft) -> dict[str, str | None]:
    header = draft.header.get("invoice_currency")
    chosen = header.value if header is not None and isinstance(header.value, str) else None
    if header is not None and header.status is FieldStatus.EDITED:
        return {line.line_key: chosen for line in draft.lines}
    stated = _per_document(header)
    distinct = {currency for found in stated.values() for currency in found}
    settled = chosen if len(distinct) <= 1 else None
    result: dict[str, str | None] = {}
    for line in draft.lines:
        own = stated.get(line.source_document_id or "", set())
        result[line.line_key] = (next(iter(own)) if len(own) == 1 else None) if own else settled
    return result


def invoice_totals(draft: ImportDeclarationDraft) -> Mapping[str, tuple[Decimal, tuple[str, ...]]]:
    """Each document's own printed total (its first candidate) and the observations behind it."""
    field = draft.header.get("invoice_total")
    found: dict[str, tuple[Decimal, tuple[str, ...]]] = {}
    for candidate in field.decision.candidates if field is not None else ():
        if isinstance(candidate.value, Decimal):
            found.setdefault(candidate.document_id, (candidate.value, candidate.observation_ids))
    return found


def _per_document(field: DraftField | None) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for candidate in field.decision.candidates if field is not None else ():
        if isinstance(candidate.value, str) and candidate.value:
            found.setdefault(candidate.document_id, set()).add(candidate.value)
    return found
