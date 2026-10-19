"""Projection step 6: the import VAT base, indicative (VAT Directive Art. 85-86; Bulgarian
VAT Act Art. 55). Pure; code decides.

customs value + the duty estimate + the service charges after entry that go into the VAT
base (draft/value.py). MISV computes the real VAT; this figure shows what it will be based
on, with every part traceable: the lines' customs values, the duties, and each service
line's observations.
"""

from decimal import Decimal

from docuai.draft.model import ImportDeclarationDraft
from docuai.draft.valuation import VatBase


def vat_base(draft: ImportDeclarationDraft) -> VatBase | None:
    valuation = draft.valuation
    if valuation is None or not valuation.lines:
        return None
    customs_value = sum((line.customs_value for line in valuation.lines), Decimal(0))
    amounts = {d.line_key: d.amount for d in draft.duties}
    duty = sum((a for a in amounts.values() if a is not None), Decimal(0))
    complete = all(amounts.get(line.line_key) is not None for line in valuation.lines)
    incidental = sum(
        (
            s.amount
            for s in valuation.services
            if s.treatment == "vat_base" and s.amount is not None
        ),
        Decimal(0),
    )
    return VatBase(
        currency=valuation.currency,
        customs_value=customs_value,
        duty=duty,
        duty_complete=complete,
        incidental=incidental,
        total=customs_value + duty + incidental,
    )
