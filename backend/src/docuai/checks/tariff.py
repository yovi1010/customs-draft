"""Reference-data rules (ARCHITECTURE.md §9.1): TARIC codes and exchange rates on the declaration
date."""

from collections.abc import Iterator

from docuai.checks.catalogue import CheckInput, Rule
from docuai.checks.common import actions, ids
from docuai.draft.findings import Finding


def _digits(value: str | None) -> str:
    return "".join(ch for ch in value or "" if ch.isdigit())


def code_not_valid(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """HS-01: TARIC doesn't know the line's code, or it isn't declarable, on that date."""
    by_printed = {lookup.printed: lookup for lookup in data.code_lookups}
    for line in data.draft.lines:
        field = line.fields.get("commodity_code")
        code = _digits(str(field.value)) if field is not None and field.value is not None else ""
        lookup = by_printed.get(code)
        if lookup is None or lookup.status not in ("invalid", "not_found"):
            continue
        target = f"lines[{line.line_key}].commodity_code"
        yield Finding(
            rule_id=rule.rule_id,
            severity=rule.severity,
            targets=(target,),
            observation_ids=ids(field),
            message_key=rule.message_key,
            params={
                "code": code,
                "date": lookup.reference_date,
                "candidates": ", ".join(c.code for c in lookup.candidates),
            },
            actions=actions(target),
        )


def code_incomplete(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """HS-02: the code is 6 or 8 digits and TARIC has several declarable completions."""
    by_printed = {lookup.printed: lookup for lookup in data.code_lookups}
    for line in data.draft.lines:
        field = line.fields.get("commodity_code")
        code = _digits(str(field.value)) if field is not None and field.value is not None else ""
        lookup = by_printed.get(code)
        if lookup is None or lookup.status != "ambiguous":
            continue
        target = f"lines[{line.line_key}].commodity_code"
        yield Finding(
            rule_id=rule.rule_id,
            severity=rule.severity,
            targets=(target,),
            observation_ids=ids(field),
            message_key=rule.message_key,
            params={
                "code": code,
                "candidates": "; ".join(f"{c.code} {c.description}" for c in lookup.candidates),
            },
            actions=actions(target),
        )


def rate_missing(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """VAL-03: a currency the customs value needs has no customs exchange rate."""
    valuation = data.draft.valuation
    if valuation is None or not valuation.missing_rates:
        return
    currency = data.draft.header.get("invoice_currency")
    yield Finding(
        rule_id=rule.rule_id,
        severity=rule.severity,
        targets=("header.invoice_currency",),
        observation_ids=ids(currency),
        message_key=rule.message_key,
        params={"currencies": ", ".join(valuation.missing_rates)},
        actions=actions("header.invoice_currency"),
    )


def supplementary_missing(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """SUP-01: TARIC requires supplementary units for the code and the line has none."""
    for need in data.draft.supplementary_needs:
        line = data.draft.line(need.line_key)
        field = line.fields.get("supplementary_units") if line is not None else None
        if line is None or (field is not None and field.value is not None):
            continue
        target = f"lines[{need.line_key}].supplementary_units"
        yield Finding(
            rule_id=rule.rule_id,
            severity=rule.severity,
            targets=(target,),
            observation_ids=(),
            message_key=rule.message_key,
            params={"unit": need.unit},
            actions=actions(target),
        )
