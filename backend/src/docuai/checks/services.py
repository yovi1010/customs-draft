"""Rules on service invoices: where a service amount was put without enough to go on."""

from collections.abc import Iterator
from decimal import Decimal

from docuai.checks.catalogue import CheckInput, Rule
from docuai.checks.common import KEEP_AS_IS
from docuai.draft.findings import CommandTemplate, Finding

TARGET = "header.invoice_total"  # opens the Values detail: the customs value and VAT base ledger


def route_across_entry(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """SVC-01: a carriage from outside the Union to a place inside it was added in full."""
    yield from _added(rule, data, "across_entry")


def place_unknown(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """SVC-02: a service whose place couldn't be told was added as a cost before entry."""
    yield from _added(rule, data, "place_unknown")


def _added(rule: Rule, data: CheckInput, reason: str) -> Iterator[Finding]:
    valuation = data.draft.valuation
    found = [s for s in (valuation.services if valuation else ()) if s.reason == reason]
    if not found:
        return
    amount = sum((s.amount for s in found if s.amount is not None), Decimal(0))
    yield Finding(
        rule_id=rule.rule_id,
        severity=rule.severity,
        targets=(TARGET,),
        observation_ids=tuple(oid for s in found for oid in s.observation_ids),
        message_key=rule.message_key,
        params={
            "count": str(len(found)),
            "amount": str(amount),
            "currency": valuation.currency if valuation else "",
            "services": "; ".join(s.description or "" for s in found),
        },
        actions=(CommandTemplate(kind="AcceptFinding", target=TARGET, label_key=KEEP_AS_IS),),
        impact=amount,
    )
