"""Supporting documents: the key fields of tier-2 documents, one entry per usable document.

They become the declaration's document list in M3 (DE 12 03) and feed checks such as
INC-01 (a freight or insurance amount is present). Values are normalised like any slot.

Each entry also says which lines it can be for (draft/origin_proofs.py): the origins it
states, and the packet's invoices it names (``document.invoice_ref`` matched to an
invoice's number); naming none of them, it is for every line.

An invoice is not a supporting document itself, but an invoice declaration printed on it
is: an origin declaration (N864) whose reference is the invoice's number and date, for
that invoice's lines. Only a text worded as a declaration counts (origin_statements).
"""

from collections.abc import Iterable, Mapping, Sequence
from decimal import Decimal

from docuai.draft.currency_signs import currency_signs
from docuai.draft.document_types import load_document_types
from docuai.draft.documents import DocumentInfo
from docuai.draft.field_keys import ValueKind
from docuai.draft.model import ActiveDocument, OriginStatement, SupportingDocument
from docuai.draft.slots import normalize_value
from docuai.facts.observations import Observation

_TEXT_KEYS = {"document.number": "number", "document.date": "date", "document.issuer": "issuer"}
_ORIGIN_KEYS = ("document.origin", "row.origin")
ORIGIN_DECLARATION = "origin_declaration"


def supporting_documents(
    observations: Iterable[Observation],
    documents: Iterable[DocumentInfo],
    active: Iterable[ActiveDocument],
    statements: Sequence[OriginStatement] = (),
) -> tuple[SupportingDocument, ...]:
    separators = {d.document_id: d.decimal_separator for d in documents}
    observations = tuple(observations)
    signs = currency_signs(observations)
    values: dict[str, dict[str, str | Decimal]] = {}
    origins: dict[str, list[str]] = {}
    refs: dict[str, list[str]] = {}
    for observation in observations:
        document_id = observation.source.document_id
        key = observation.field_key
        if key in _ORIGIN_KEYS:
            country = normalize_value(ValueKind.COUNTRY, observation.raw_value, None)
            stated = origins.setdefault(document_id, [])
            if isinstance(country, str) and country not in stated:
                stated.append(country)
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
        elif key == "document.currency" and (
            code := signs.code(observation.raw_value, document_id)
        ):
            found.setdefault("currency", code)
        elif key == "document.origin":
            found.setdefault("origin", observation.raw_value)
        elif key == "document.invoice_ref":
            refs.setdefault(document_id, []).append(observation.raw_value)
    types = load_document_types()
    usable = [d for d in active if d.usable]
    declared = {s.document_id for s in statements if s.declaration}
    numbers = {
        d.document_id: _reference(number)
        for d in usable
        if types.invoice_like(d.doc_type)
        and isinstance(number := values.get(d.document_id, {}).get("number"), str)
    }
    result = []
    for document in usable:
        found = values.get(document.document_id, {})
        doc_type = document.doc_type
        if types.invoice_like(doc_type):
            if document.document_id not in declared:
                continue
            doc_type = ORIGIN_DECLARATION  # the statement, referenced by the invoice
            invoices: tuple[str, ...] = (document.document_id,)
        elif not found:
            continue
        else:
            invoices = _invoices(refs.get(document.document_id, ()), numbers)
        amount = found.get("amount")
        result.append(
            SupportingDocument(
                document_id=document.document_id,
                doc_type=doc_type,
                number=_text(found.get("number")),
                date=_text(found.get("date")),
                issuer=_text(found.get("issuer")),
                amount=amount if isinstance(amount, Decimal) else None,
                currency=_text(found.get("currency")),
                origins=tuple(origins.get(document.document_id, ())),
                invoices=invoices,
            )
        )
    return tuple(result)


def _invoices(refs: Iterable[str], numbers: Mapping[str, str]) -> tuple[str, ...]:
    """The packet's invoices a document names; () when it names none of them."""
    wanted = {_reference(ref) for ref in refs} - {""}
    return tuple(document_id for document_id, number in numbers.items() if number in wanted)


def _reference(text: str) -> str:
    """'INV-118' and 'inv 118' are the same reference: letters and digits only, any case."""
    return "".join(ch for ch in text.casefold() if ch.isalnum())


def _text(value: str | Decimal | None) -> str | None:
    return value if isinstance(value, str) else None
