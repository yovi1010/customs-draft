"""Projection step 6: customs value per line (UCC Art. 70 and 71). Pure; code decides.

The item price (after invoice deductions, and after the user's edits) is converted to the
national currency at the customs rate. When the Incoterm leaves freight or insurance out
of the price and a freight invoice or insurance document gives the amount, that amount is
converted and spread over the lines (freight by gross mass, insurance by value, as
valuation.yaml says) and added under one code. A document without a currency is read in
the invoice currency. The statistical value equals the customs value for now.

Rates are per euro, so the national currency is the euro (Bulgaria from 2026). Without a
rate for a currency that is needed, no value is computed and the missing currencies are
listed for VAL-03.
"""

from collections.abc import Callable, Sequence
from decimal import Decimal
from typing import Literal

from docuai.draft.derived import CENT, allocate
from docuai.draft.model import DraftField, GoodsLine, ImportDeclarationDraft, SupportingDocument
from docuai.draft.valuation import Addition, ExchangeRate, LineValue, Valuation, ValuationRules

type Converter = Callable[[Decimal, str], Decimal]


def value_goods(
    draft: ImportDeclarationDraft, rates: Sequence[ExchangeRate], rules: ValuationRules
) -> Valuation | None:
    currency = _text(draft.header.get("invoice_currency"))
    if currency is None:
        return None
    national = rules.national_currency
    incoterm = _text(draft.header.get("incoterm"))
    included = rules.incoterms.get(incoterm) if incoterm else None
    freight = (
        _documents(draft, rules.freight_documents) if included and not included.freight else ()
    )
    insurance = (
        _documents(draft, rules.insurance_documents) if included and not included.insurance else ()
    )
    by_currency = {rate.currency: rate for rate in rates}
    if national not in by_currency:
        by_currency[national] = ExchangeRate(
            currency=national, per_eur=Decimal(1), published_on=None, source=""
        )
    needed = {currency, *(d.currency or currency for d in (*freight, *insurance))}
    missing = tuple(sorted(c for c in needed if c not in by_currency))
    prices = [_decimal(line.fields.get("amount")) for line in draft.lines]
    valuation = Valuation(
        method=rules.valuation_method,
        currency=national,
        invoice_currency=currency,
        rate=by_currency.get(currency),
        incoterm=incoterm,
        missing_rates=missing,
    )
    known = [p for p in prices if p is not None]
    if missing or not draft.lines or len(known) != len(prices):
        return valuation

    def to_national(amount: Decimal, unit: str) -> Decimal:
        return (amount / by_currency[unit].per_eur).quantize(CENT)

    freight_total = _total(freight, currency, to_national)
    insurance_total = _total(insurance, currency, to_national)
    shares: list[list[Addition]] = [[] for _ in draft.lines]
    spread: tuple[tuple[Literal["freight", "insurance"], Decimal | None, str], ...] = (
        ("freight", freight_total, rules.freight_basis),
        ("insurance", insurance_total, rules.insurance_basis),
    )
    for kind, total, basis in spread:
        if total is None:
            continue
        for share, found in zip(
            allocate(total, _weights(draft.lines, basis, known)), shares, strict=True
        ):
            found.append(Addition(code=rules.addition_code, kind=kind, amount=share))
    lines = []
    for line, price, additions in zip(draft.lines, known, shares, strict=True):
        base = to_national(price, currency)
        value = base + sum((a.amount for a in additions), Decimal(0))
        lines.append(
            LineValue(
                line_key=line.line_key,
                item_price=price,
                item_price_national=base,
                additions=tuple(additions),
                customs_value=value,
                statistical_value=value,
            )
        )
    return valuation.model_copy(
        update={"freight": freight_total, "insurance": insurance_total, "lines": tuple(lines)}
    )


def _documents(
    draft: ImportDeclarationDraft, doc_types: Sequence[str]
) -> tuple[SupportingDocument, ...]:
    return tuple(
        d
        for d in draft.supporting_documents
        if d.doc_type in doc_types and d.amount is not None and d.amount > 0
    )


def _total(
    documents: Sequence[SupportingDocument], currency: str, convert: Converter
) -> Decimal | None:
    if not documents:
        return None
    return sum(
        (convert(d.amount, d.currency or currency) for d in documents if d.amount is not None),
        Decimal(0),
    )


def _weights(lines: Sequence[GoodsLine], basis: str, prices: list[Decimal]) -> list[Decimal]:
    """The basis field of every line; the line amounts when one is missing; else equal."""
    values = [_decimal(line.fields.get(basis)) for line in lines]
    known = [v for v in values if v is not None]
    for weights in (known if len(known) == len(values) else [], prices):
        if weights and sum(weights, Decimal(0)) > 0:
            return weights
    return [Decimal(1)] * len(lines)


def _decimal(field: DraftField | None) -> Decimal | None:
    return field.value if field is not None and isinstance(field.value, Decimal) else None


def _text(field: DraftField | None) -> str | None:
    return field.value if field is not None and isinstance(field.value, str) else None
