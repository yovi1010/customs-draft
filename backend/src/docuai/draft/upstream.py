"""Projection step 1: upstream invoices are not this import's invoice.

A packet can hold an earlier purchase in the chain, e.g. the manufacturer's invoice to
the exporter next to the exporter's invoice to the importer. When the buyer on invoice A
is the seller on invoice B, A is upstream of B: its values don't describe this import,
so it isn't used for the draft (finding DOC-03). The names are compared folded, by
character trigrams, because the same company is spelled differently on each document.
A user who sets A's type explicitly overrides this.
"""

from collections.abc import Iterable, Set

from docuai.core.text import trigram_similarity
from docuai.draft.document_types import load_document_types
from docuai.draft.model import ActiveDocument
from docuai.facts.observations import Observation

SAME_PARTY = 0.6


def mark_upstream(
    documents: Iterable[ActiveDocument],
    observations: Iterable[Observation],
    typed_by_user: Set[str],
) -> tuple[ActiveDocument, ...]:
    documents = tuple(documents)
    types = load_document_types()
    invoices = [d for d in documents if d.usable and types.invoice_like(d.doc_type)]
    sellers = _first_values(observations, "header.exporter_name")
    buyers = _first_values(observations, "header.importer_name")
    upstream: dict[str, str] = {}
    for earlier in invoices:
        buyer = buyers.get(earlier.document_id)
        if buyer is None or earlier.document_id in typed_by_user:
            continue
        for later in invoices:
            seller = sellers.get(later.document_id)
            if later is earlier or seller is None:
                continue
            if trigram_similarity(buyer, seller) >= SAME_PARTY:
                upstream[earlier.document_id] = later.document_id
                break
    return tuple(
        d.model_copy(update={"upstream_of": upstream[d.document_id]})
        if d.document_id in upstream
        else d
        for d in documents
    )


def _first_values(observations: Iterable[Observation], key: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for observation in observations:
        if observation.field_key == key:
            found.setdefault(observation.source.document_id, observation.raw_value)
    return found
