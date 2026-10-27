"""Customs value as a projection output, and its inputs (ARCHITECTURE.md §7, step 6).

Exchange rates are reference snapshots fetched outside the projection (reference/rates.py);
the Incoterm rules are data (valuation.yaml), loaded outside project() like the template.
"""

from collections.abc import Mapping
from decimal import Decimal
from importlib.resources import files
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ExchangeRate(_Frozen):
    currency: str  # ISO 4217
    per_eur: Decimal  # units of the currency for one euro
    published_on: str | None  # ISO date of the ECB publication; None for EUR
    source: str  # "ECB", or "" for EUR


class IncludedCosts(_Frozen):
    freight: bool
    insurance: bool


class ValuationRules(_Frozen):
    national_currency: str
    valuation_method: str
    addition_code: str
    freight_basis: str
    insurance_basis: str
    incoterms: Mapping[str, IncludedCosts]


def load_valuation_rules(text: str | None = None) -> ValuationRules:
    source = (
        text
        if text is not None
        else files(__package__).joinpath("valuation.yaml").read_text(encoding="utf-8")
    )
    return ValuationRules.model_validate(yaml.safe_load(source))


# Where a service is done or carried, relative to the goods' entry into the Union.
type Segment = Literal["before_entry", "after_entry", "across_entry", "unknown"]
# Where a service amount goes; why, for the ledger (workspace.value.reason.<reason>).
type Treatment = Literal["customs_value", "vat_base", "neither"]
type Reason = Literal[
    "before_entry", "across_entry", "place_unknown", "in_price", "no_incoterm", "after_entry",
    "vat_charged", "kind_vat_base", "kind_neither",
]  # fmt: skip


class ServiceCharge(_Frozen):
    """One service line of a service invoice, with where it applies (draft/services.py)."""

    document_id: str
    doc_type: str
    row_id: str | None  # None: a document amount without service lines
    description: str | None
    kind: str  # a kind of services.yaml
    amount: Decimal | None  # in ``currency``, before VAT
    currency: str | None  # None: the invoice currency
    segment: Segment | None  # None for kinds whose treatment doesn't depend on the place
    vat_charged: bool  # the invoice charges VAT on it (a domestic supply)
    observation_ids: tuple[str, ...]


class ServiceValue(_Frozen):
    """Where a service charge went (draft/value.py): its treatment and national amount."""

    document_id: str
    row_id: str | None
    description: str | None
    kind: str
    treatment: Treatment
    reason: Reason
    addition: Literal["freight", "insurance"] | None  # the customs value addition it counts as
    amount: Decimal | None  # national currency; None without an amount or a rate
    observation_ids: tuple[str, ...]


class Addition(_Frozen):
    code: str  # DE 14 11 additions and deductions code
    kind: Literal["freight", "insurance"]
    amount: Decimal  # national currency


class LineValue(_Frozen):
    """The value ledger of one line: item price, additions, customs and statistical value."""

    line_key: str
    item_price: Decimal  # in ``currency``, after invoice deductions
    currency: str  # the currency of the line's own invoice (draft/currency.py)
    rate: ExchangeRate | None  # that currency's customs rate; None for the national currency
    item_price_national: Decimal
    additions: tuple[Addition, ...] = ()
    customs_value: Decimal  # national currency
    statistical_value: Decimal  # national currency; equal to the customs value for now


class Valuation(_Frozen):
    method: str
    currency: str  # national currency
    invoice_currency: str  # the header's; a line of another invoice has its own (LineValue)
    rate: ExchangeRate | None  # the invoice currency's customs rate
    incoterm: str | None
    missing_rates: tuple[str, ...] = ()  # currencies needed without a rate (VAL-03)
    freight: Decimal | None = None  # added to the lines, national currency; None when not added
    insurance: Decimal | None = None
    lines: tuple[LineValue, ...] = ()  # empty when a rate or a line amount is missing
    services: tuple[ServiceValue, ...] = ()  # every service charge and where it went


class VatBase(_Frozen):
    """The import VAT base (VAT Act Art. 55): indicative, MISV computes the real one."""

    currency: str  # national currency
    customs_value: Decimal
    duty: Decimal  # the indicative duty estimate (draft/duty.py)
    duty_complete: bool  # False when a line has no duty amount (specific duty, no measure)
    incidental: Decimal  # service charges after entry, treatment vat_base
    total: Decimal


class LineDuty(_Frozen):
    """The indicative duty of one line (draft/duty.py); MISV computes the real one."""

    line_key: str
    measure_type: str
    description: str
    duty_rate: str | None  # as TARIC writes it
    percent: Decimal | None
    preference: bool
    amount: Decimal | None  # national currency; None without a customs value or a percent


class FurtherMeasure(_Frozen):
    """A TARIC duty measure for a line that the estimate does not compute (draft/duty.py):
    anti-dumping, additional duties, or a rate for one producer (an additional code)."""

    line_key: str
    measure_type: str
    name: str  # duty.yaml names, else TARIC's description
    duty_rate: str | None  # as TARIC writes it
    additional_code: str | None
