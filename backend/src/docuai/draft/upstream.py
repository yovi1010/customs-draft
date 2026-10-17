"""Projection step 1: documents of an earlier purchase in the chain are not used.

A packet can hold an earlier purchase, e.g. the manufacturer's invoice to the exporter
and the bill of lading of that delivery, next to the exporter's invoice to the importer.
A document whose buyer (an invoice's buyer, a transport document's consignee) is the
seller on another invoice in the packet is upstream of that invoice: its values don't
describe this import, so it isn't used for the draft (finding DOC-03). Names are compared
folded, by character trigrams, because the same company is spelled differently on each
document. A user who sets such a document's type explicitly overrides this.
"""

from collections.abc import Iterable, Set

from docuai.core.text import trigram_similarity
from docuai.draft.document_types import load_document_types
from docuai.draft.model import ActiveDocument
from docuai.facts.observations import Observation

SAME_PARTY = 0.6
BUYER_KEYS = ("header.importer_name", "document.consignee")


def mark_upstream(
    documents: Iterable[ActiveDocument],
    observations: Iterable[Observation],
    typed_by_user: Set[str],
) -> tuple[ActiveDocument, ...]:
    documents = tuple(documents)
    observations = tuple(observations)
    types = load_document_types()
    invoices = [d for d in documents if d.usable and types.invoice_like(d.doc_type)]
    sellers = _first_values(observations, ("header.exporter_name",))
    buyers = _first_values(observations, BUYER_KEYS)
    upstream: dict[str, str] = {}
    for document in documents:
        buyer = buyers.get(document.document_id)
        if not document.usable or buyer is None or document.document_id in typed_by_user:
            continue
        for invoice in invoices:
            seller = sellers.get(invoice.document_id)
            if invoice is document or seller is None or invoice.document_id in upstream:
                continue
            if trigram_similarity(buyer, seller) >= SAME_PARTY:
                upstream[document.document_id] = invoice.document_id
                break
    return tuple(
        d.model_copy(update={"upstream_of": upstream[d.document_id]})
        if d.document_id in upstream
        else d
        for d in documents
    )


def _first_values(observations: Iterable[Observation], keys: tuple[str, ...]) -> dict[str, str]:
    found: dict[str, str] = {}
    for observation in observations:
        if observation.field_key in keys:
            found.setdefault(observation.source.document_id, observation.raw_value)
    return found
