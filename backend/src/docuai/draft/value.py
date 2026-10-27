"""Projection step 6: customs value per line (UCC Art. 70 and 71). Pure; code decides.

The item price (after invoice deductions, and after the user's edits) is converted to the
national currency at the customs rate. Each service line of a service invoice
(draft/services.py) goes where services.yaml says: a cost up to the entry into the Union
is added when the Incoterm leaves it out of the price (freight by gross mass, insurance by
value, as valuation.yaml says) under one code; a cost after entry goes into the VAT base
only (draft/vat.py), unless the invoice already charges VAT on it; some go into neither.
Each line is converted from its own invoice's currency (draft/currency.py); when a line's
currency can't be told, no value is computed rather than mixing currencies (VAL-02 asks).
The statistical value equals the customs value for now.

Rates are per euro, so the national currency is the euro (Bulgaria from 2026). Without a
rate for a currency that is needed, no value is computed and the missing currencies are
listed for VAL-03.
"""

from collections.abc import Sequence
from decimal import Decimal
from typing import Literal

from docuai.draft.currency import line_currencies
from docuai.draft.derived import CENT, allocate
from docuai.draft.model import DraftField, GoodsLine, ImportDeclarationDraft
from docuai.draft.services import ServiceRules
from docuai.draft.valuation import (
    Addition,
    ExchangeRate,
    IncludedCosts,
    LineValue,
    Reason,
    ServiceCharge,
    ServiceValue,
    Treatment,
    Valuation,
    ValuationRules,
)


def value_goods(
    draft: ImportDeclarationDraft,
    rates: Sequence[ExchangeRate],
    rules: ValuationRules,
    charges: Sequence[ServiceCharge] = (),
    services: ServiceRules | None = None,
) -> Valuation | None:
    currency = _text(draft.header.get("invoice_currency"))
    if currency is None:
        return None
    national = rules.national_currency
    incoterm = _text(draft.header.get("incoterm"))
    included = rules.incoterms.get(incoterm) if incoterm else None
    by_currency = {rate.currency: rate for rate in rates}
    if national not in by_currency:
        by_currency[national] = ExchangeRate(
            currency=national, per_eur=Decimal(1), published_on=None, source=""
        )

    def to_national(amount: Decimal, unit: str) -> Decimal:
        return (amount / by_currency[unit].per_eur).quantize(CENT)

    placed = [_place(c, included, services) for c in charges]
    counted = [
        c for c, (treatment, _, _) in zip(charges, placed, strict=True) if treatment != "neither"
    ]
    per_line = line_currencies(draft)
    priced = {c for c in per_line.values() if c is not None}
    needed = {
        *(priced or {currency}),
        *(c.currency or currency for c in counted if c.amount is not None),
    }
    missing = tuple(sorted(c for c in needed if c not in by_currency))
    values = tuple(
        ServiceValue(
            document_id=c.document_id,
            row_id=c.row_id,
            description=c.description,
            kind=c.kind,
            treatment=treatment,
            reason=reason,
            addition=addition,
            amount=(
                to_national(c.amount, c.currency or currency)
                if c.amount is not None and (c.currency or currency) in by_currency
                else None
            ),
            observation_ids=c.observation_ids,
        )
        for c, (treatment, reason, addition) in zip(charges, placed, strict=True)
    )
    prices = [_decimal(line.fields.get("amount")) for line in draft.lines]
    valuation = Valuation(
        method=rules.valuation_method,
        currency=national,
        invoice_currency=currency,
        rate=by_currency.get(currency),
        incoterm=incoterm,
        missing_rates=missing,
        services=values,
    )
    known = [p for p in prices if p is not None]
    if missing or not draft.lines or len(known) != len(prices) or None in per_line.values():
        return valuation

    freight_total = _added(values, "freight")
    insurance_total = _added(values, "insurance")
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
        unit = per_line[line.line_key] or currency
        base = to_national(price, unit)
        value = base + sum((a.amount for a in additions), Decimal(0))
        lines.append(
            LineValue(
                line_key=line.line_key,
                item_price=price,
                currency=unit,
                rate=by_currency[unit] if unit != national else None,
                item_price_national=base,
                additions=tuple(additions),
                customs_value=value,
                statistical_value=value,
            )
        )
    return valuation.model_copy(
        update={"freight": freight_total, "insurance": insurance_total, "lines": tuple(lines)}
    )


def _place(
    charge: ServiceCharge, included: IncludedCosts | None, rules: ServiceRules | None
) -> tuple[Treatment, Reason, Literal["freight", "insurance"] | None]:
    """Where one service charge goes, and why (services.yaml, valuation.yaml)."""
    rule = rules.kind(charge.kind) if rules is not None else None
    addition = rule.addition if rule is not None else None
    if rule is None:
        return "neither", "kind_neither", None
    if rule.basis == "fixed" and rule.treatment != "customs_value":
        treatment: Treatment = rule.treatment or "neither"
        if treatment == "vat_base":
            return (
                ("neither", "vat_charged", None)
                if charge.vat_charged
                else ("vat_base", "kind_vat_base", None)
            )
        return "neither", "kind_neither", None
    if charge.segment == "after_entry":
        if charge.vat_charged:
            return "neither", "vat_charged", None
        return "vat_base", "after_entry", None
    if included is None:
        return "neither", "no_incoterm", addition
    if addition is not None and (included.freight if addition == "freight" else included.insurance):
        return "neither", "in_price", addition
    reasons: dict[str | None, Reason] = {"across_entry": "across_entry", "unknown": "place_unknown"}
    return "customs_value", reasons.get(charge.segment, "before_entry"), addition


def _added(values: Sequence[ServiceValue], addition: str) -> Decimal | None:
    found = [
        v.amount
        for v in values
        if v.treatment == "customs_value" and v.addition == addition and v.amount is not None
    ]
    return sum(found, Decimal(0)) if found else None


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
