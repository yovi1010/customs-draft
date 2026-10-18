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
    freight_documents: tuple[str, ...]
    insurance_documents: tuple[str, ...]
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


class Addition(_Frozen):
    code: str  # DE 14 11 additions and deductions code
    kind: Literal["freight", "insurance"]
    amount: Decimal  # national currency


class LineValue(_Frozen):
    """The value ledger of one line: item price, additions, customs and statistical value."""

    line_key: str
    item_price: Decimal  # invoice currency, after invoice deductions
    item_price_national: Decimal
    additions: tuple[Addition, ...] = ()
    customs_value: Decimal  # national currency
    statistical_value: Decimal  # national currency; equal to the customs value for now


class Valuation(_Frozen):
    method: str
    currency: str  # national currency
    invoice_currency: str
    rate: ExchangeRate | None  # the invoice currency's customs rate
    incoterm: str | None
    missing_rates: tuple[str, ...] = ()  # currencies needed without a rate (VAL-03)
    freight: Decimal | None = None  # added to the lines, national currency; None when not added
    insurance: Decimal | None = None
    lines: tuple[LineValue, ...] = ()  # empty when a rate or a line amount is missing


class LineDuty(_Frozen):
    """The indicative duty of one line (draft/duty.py); MISV computes the real one."""

    line_key: str
    measure_type: str
    description: str
    duty_rate: str | None  # as TARIC writes it
    percent: Decimal | None
    preference: bool
    amount: Decimal | None  # national currency; None without a customs value or a percent
