"""Supporting documents: the key fields of tier-2 documents, one entry per usable document.

They become the declaration's document list in M3 (DE 12 03) and feed checks such as
INC-01 (a freight or insurance amount is present). Values are normalised like any slot.
"""

from collections.abc import Iterable
from decimal import Decimal

from docuai.core.currencies import currency_code
from docuai.draft.documents import DocumentInfo
from docuai.draft.field_keys import ValueKind
from docuai.draft.model import ActiveDocument, SupportingDocument
from docuai.draft.slots import normalize_value
from docuai.facts.observations import Observation

_TEXT_KEYS = {"document.number": "number", "document.date": "date", "document.issuer": "issuer"}


def supporting_documents(
    observations: Iterable[Observation],
    documents: Iterable[DocumentInfo],
    active: Iterable[ActiveDocument],
) -> tuple[SupportingDocument, ...]:
    separators = {d.document_id: d.decimal_separator for d in documents}
    values: dict[str, dict[str, str | Decimal]] = {}
    for observation in observations:
        document_id = observation.source.document_id
        key = observation.field_key
        found = values.setdefault(document_id, {}) if key.startswith("document.") else None
        if found is None:
            continue
        if key in _TEXT_KEYS:
            found.setdefault(_TEXT_KEYS[key], observation.raw_value)
        elif key == "document.amount":
            raw = observation.raw_value
            amount = normalize_value(ValueKind.AMOUNT, raw, separators.get(document_id))
            if isinstance(amount, Decimal):
                found.setdefault("amount", amount)
        elif key == "document.currency" and (code := currency_code(observation.raw_value)):
            found.setdefault("currency", code)
    result = []
    for document in active:
        found = values.get(document.document_id)
        if not document.usable or not found:
            continue
        amount = found.get("amount")
        result.append(
            SupportingDocument(
                document_id=document.document_id,
                doc_type=document.doc_type,
                number=_text(found.get("number")),
                date=_text(found.get("date")),
                issuer=_text(found.get("issuer")),
                amount=amount if isinstance(amount, Decimal) else None,
                currency=_text(found.get("currency")),
            )
        )
    return tuple(result)


def _text(value: str | Decimal | None) -> str | None:
    return value if isinstance(value, str) else None
