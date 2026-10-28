"""Projection step 6 input: the service lines of service invoices, and where each applies.

The model reports each line as printed, the kind of service (a fixed list) and the
country it reads for each place (extract/services.py). Code decides the rest from
services.yaml: a printed country wins over the model's; a place in a member state is
inside the Union. A carriage that starts outside and ends inside crosses the entry point;
nothing in the packet says yet how much of it lies before the border, so the whole amount
counts as before entry and a check says so (SVC-01). A line whose place can't be told but
whose invoice charges VAT is a supply inside the country: after entry. A line without a
currency takes the document's; a sign several currencies print ("$") is read from its
document (draft/currency_signs.py). Pure; no I/O.
"""

from collections.abc import Iterable, Mapping
from decimal import Decimal
from importlib.resources import files
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict

from docuai.core.countries import country_of_place
from docuai.core.numbers import DecimalSeparator
from docuai.draft.currency_signs import CurrencySigns, currency_signs
from docuai.draft.documents import DocumentInfo
from docuai.draft.field_keys import ValueKind
from docuai.draft.model import ActiveDocument
from docuai.draft.slots import normalize_value
from docuai.draft.valuation import Segment, ServiceCharge, Treatment
from docuai.facts.observations import Observation


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class KindRule(_Frozen):
    basis: Literal["route", "place", "fixed"]
    treatment: Treatment | None = None  # basis fixed only
    addition: Literal["freight", "insurance"] | None = None


class ServiceRules(_Frozen):
    version: int
    union_countries: frozenset[str]
    service_documents: tuple[str, ...]
    unlisted_kind: str
    kinds: Mapping[str, KindRule]

    def kind(self, name: str) -> KindRule:
        return self.kinds.get(name) or self.kinds["other"]


def load_service_rules(text: str | None = None) -> ServiceRules:
    source = (
        text
        if text is not None
        else files(__package__).joinpath("services.yaml").read_text(encoding="utf-8")
    )
    return ServiceRules.model_validate(yaml.safe_load(source))


def service_charges(
    observations: Iterable[Observation],
    documents: Iterable[DocumentInfo],
    active: Iterable[ActiveDocument],
    rules: ServiceRules,
) -> tuple[ServiceCharge, ...]:
    """Every service line of the usable service documents, in document and row order."""
    observations = tuple(observations)
    signs = currency_signs(observations)
    separators = {d.document_id: d.decimal_separator for d in documents}
    usable = {d.document_id: d.doc_type for d in active if d.usable}
    rows: dict[str, dict[str, dict[str, Observation]]] = {}
    heads: dict[str, dict[str, Observation]] = {}
    for observation in observations:
        document_id = observation.source.document_id
        if usable.get(document_id) not in rules.service_documents:
            continue
        key = observation.field_key
        if key.startswith("service.") and observation.row_id is not None:
            row = rows.setdefault(document_id, {}).setdefault(observation.row_id, {})
            row.setdefault(key, observation)
        elif key.startswith("document."):
            heads.setdefault(document_id, {}).setdefault(key, observation)
    found: list[ServiceCharge] = []
    for document_id, doc_type in usable.items():
        if doc_type not in rules.service_documents:
            continue
        head = heads.get(document_id, {})
        separator = separators.get(document_id)
        vat = _amount(head.get("document.vat_rate"), separator)
        charged = vat is not None and vat > 0
        lines = rows.get(document_id, {})
        for row_id, row in lines.items():  # in extraction order: the document's order
            if "service.currency" not in row and "document.currency" in head:
                row = {**row, "service.currency": head["document.currency"]}
            found.append(
                _charge(document_id, doc_type, row_id, row, charged, separator, rules, signs)
            )
        total = head.get("document.amount")
        if not lines and total is not None:
            fields = {"service.amount": total}
            if "document.currency" in head:
                fields["service.currency"] = head["document.currency"]
            found.append(
                _charge(document_id, doc_type, None, fields, charged, separator, rules, signs)
            )
    return tuple(found)


def _charge(
    document_id: str,
    doc_type: str,
    row_id: str | None,
    row: Mapping[str, Observation],
    vat_charged: bool,
    separator: DecimalSeparator | None,
    rules: ServiceRules,
    signs: CurrencySigns,
) -> ServiceCharge:
    described = row.get("service.description")
    read = described.normalized_value if described is not None else None
    kind = read if read in rules.kinds and read is not None else "other"
    kind = rules.unlisted_kind if described is None else kind
    rule = rules.kind(kind)
    start = _country(row.get("service.from_place"))
    end = _country(row.get("service.to_place"))
    union = rules.union_countries
    segment: Segment | None = None
    if rule.basis == "route":
        segment = _route(start, end, union)
    elif rule.basis == "place":
        segment = _place(end or start, union)
    if segment == "unknown" and vat_charged:
        segment = "after_entry"  # charged with national VAT: a supply inside the country
    currency = row.get("service.currency")
    return ServiceCharge(
        document_id=document_id,
        doc_type=doc_type,
        row_id=row_id,
        description=described.raw_value if described else None,
        kind=kind,
        amount=_amount(row.get("service.amount"), separator),
        currency=signs.code(currency.raw_value, document_id) if currency else None,
        segment=segment,
        vat_charged=vat_charged,
        observation_ids=tuple(o.observation_id for o in row.values()),
    )


def _route(start: str | None, end: str | None, union: frozenset[str]) -> Segment:
    """Outside to outside: before entry; inside to inside: after; outside to inside: across."""
    if end is None:
        return "unknown"
    if end not in union:
        return "before_entry" if start is None or start not in union else "unknown"
    if start is None:
        return "unknown"
    return "after_entry" if start in union else "across_entry"


def _place(country: str | None, union: frozenset[str]) -> Segment:
    if country is None:
        return "unknown"
    return "after_entry" if country in union else "before_entry"


def _country(observation: Observation | None) -> str | None:
    """The country printed with the place, else the one the model read for it."""
    if observation is None:
        return None
    return country_of_place(observation.raw_value) or observation.normalized_value


def _amount(observation: Observation | None, separator: DecimalSeparator | None) -> Decimal | None:
    if observation is None:
        return None
    value = normalize_value(ValueKind.AMOUNT, observation.raw_value, separator)
    return value if isinstance(value, Decimal) else None
