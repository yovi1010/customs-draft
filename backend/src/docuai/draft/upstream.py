"""Projection step 1: documents of an earlier purchase or leg in the chain are not used.

A packet can hold an earlier purchase, e.g. the manufacturer's invoice to the exporter
and the bill of lading of that delivery, next to the exporter's invoice to the importer.
A document whose buyer (an invoice's buyer, a transport document's consignee) is the
seller on another invoice in the packet is upstream of that invoice: its values don't
describe this import, so it isn't used for the draft (finding DOC-03). Names are compared
folded, by character trigrams, because the same company is spelled differently on each
document.

A packet can also hold an earlier leg of transport: the goods came by sea to a port
outside the customs territory and were re-loaded there onto a truck, often with other
quantities. The transport document that brings the goods to this import's buyer from
outside the customs territory (upstream.yaml) is the leg that enters it. Another
transport document dispatched from a different country, to someone else, is an earlier
leg: upstream of that one. A user who sets such a document's type explicitly overrides
both detections.
"""

from collections.abc import Iterable, Sequence, Set
from functools import lru_cache
from importlib.resources import files

import yaml
from pydantic import BaseModel, ConfigDict

from docuai.core.countries import country_code, country_of_place
from docuai.core.text import trigram_similarity
from docuai.draft.document_types import load_document_types
from docuai.draft.model import ActiveDocument, UpstreamKind
from docuai.facts.observations import Observation

SAME_PARTY = 0.6
BUYER_KEYS = ("header.importer_name", "document.consignee")
CONSIGNEE = "document.consignee"  # only transport documents name one
DISPATCH = "header.country_of_dispatch"


class UpstreamRules(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: int
    customs_territory: frozenset[str]


@lru_cache(maxsize=1)
def load_upstream_rules() -> UpstreamRules:
    text = files(__package__).joinpath("upstream.yaml").read_text(encoding="utf-8")
    return UpstreamRules.model_validate(yaml.safe_load(text))


def mark_upstream(
    documents: Iterable[ActiveDocument],
    observations: Iterable[Observation],
    typed_by_user: Set[str],
) -> tuple[ActiveDocument, ...]:
    documents = tuple(documents)
    observations = tuple(observations)
    purchases = _earlier_purchases(documents, observations, typed_by_user)
    legs = _earlier_legs(documents, observations, typed_by_user, purchases)
    found = {
        **{k: (v, UpstreamKind.PURCHASE) for k, v in purchases.items()},
        **{k: (v, UpstreamKind.LEG) for k, v in legs.items()},
    }
    return tuple(
        d.model_copy(
            update={
                "upstream_of": found[d.document_id][0],
                "upstream_kind": found[d.document_id][1],
            }
        )
        if d.document_id in found
        else d
        for d in documents
    )


def _earlier_purchases(
    documents: Sequence[ActiveDocument],
    observations: Sequence[Observation],
    typed_by_user: Set[str],
) -> dict[str, str]:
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
    return upstream


def _earlier_legs(
    documents: Sequence[ActiveDocument],
    observations: Sequence[Observation],
    typed_by_user: Set[str],
    purchases: dict[str, str],
) -> dict[str, str]:
    """Transport documents of a leg before the one that enters the customs territory."""
    types = load_document_types()
    used = [d for d in documents if d.usable and d.document_id not in purchases]
    invoices = {d.document_id for d in used if types.invoice_like(d.doc_type)}
    importers = _first_values(observations, ("header.importer_name",))
    buyers = [name for document_id, name in importers.items() if document_id in invoices]
    consignees = _first_values(observations, (CONSIGNEE,))
    dispatch = {
        document_id: code
        for document_id, printed in _first_values(observations, (DISPATCH,)).items()
        if document_id in consignees
        and (code := country_code(printed) or country_of_place(printed))
    }

    def to_buyer(document_id: str) -> bool:
        consignee = consignees[document_id]
        return any(trigram_similarity(consignee, buyer) >= SAME_PARTY for buyer in buyers)

    carriage = [d for d in used if d.document_id in dispatch]
    territory = load_upstream_rules().customs_territory
    entering = [
        d for d in carriage if dispatch[d.document_id] not in territory and to_buyer(d.document_id)
    ]
    upstream: dict[str, str] = {}
    for document in carriage:
        if document.document_id in typed_by_user or to_buyer(document.document_id):
            continue
        for entry in entering:
            if dispatch[entry.document_id] != dispatch[document.document_id]:
                upstream[document.document_id] = entry.document_id
                break
    return upstream


def _first_values(observations: Iterable[Observation], keys: tuple[str, ...]) -> dict[str, str]:
    found: dict[str, str] = {}
    for observation in observations:
        if observation.field_key in keys:
            found.setdefault(observation.source.document_id, observation.raw_value)
    return found
