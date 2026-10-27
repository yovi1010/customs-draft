"""Reference-data rules (ARCHITECTURE.md §9.1): TARIC codes and exchange rates on the declaration
date."""

from collections.abc import Iterator

from docuai.checks.catalogue import CheckInput, Rule
from docuai.checks.common import actions, ids
from docuai.draft.findings import CommandTemplate, Finding
from docuai.draft.model import ChosenBy, DraftField, GoodsLine

USE_SUGGESTED_CODE = "workspace.action.use_suggested_code"
# Lookup answers that HS-01 (invalid, not found) and HS-02 (ambiguous) already report.
_REPORTED = ("invalid", "not_found", "ambiguous")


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


def further_duties(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """DUTY-01: TARIC lists duty measures for the line's code and origin that the estimate
    does not compute (anti-dumping, additional duties, producer-specific rates)."""
    by_line: dict[str, dict[str, list[str]]] = {}
    names: dict[str, str] = {}
    for measure in data.draft.further_measures:
        codes = by_line.setdefault(measure.line_key, {}).setdefault(measure.measure_type, [])
        names.setdefault(measure.measure_type, measure.name)
        if measure.additional_code and measure.additional_code not in codes:
            codes.append(measure.additional_code)
    for line_key, kinds in by_line.items():
        line = data.draft.line(line_key)
        if line is None:
            continue
        code, origin = line.fields.get("commodity_code"), line.fields.get("origin")
        listed = [
            f"{kind} {names[kind]}" + (f" ({', '.join(codes)})" if codes else "")
            for kind, codes in kinds.items()
        ]
        yield Finding(
            rule_id=rule.rule_id,
            severity=rule.severity,
            targets=(f"lines[{line_key}].commodity_code",),
            observation_ids=ids(code),
            message_key=rule.message_key,
            params={
                "code": _digits(str(code.value)) if code is not None and code.value else "",
                "origin": str(origin.value) if origin is not None and origin.value else "",
                "measures": "; ".join(listed),
            },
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


def code_missing(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """HS-00: a line has no declarable code: none, a suggestion nobody took yet, or fewer than
    10 digits. "Use suggested code" comes first when the HS suggester proposed one."""
    reported = {lookup.printed for lookup in data.code_lookups if lookup.status in _REPORTED}
    suggested = {s.line_key: s.codes[0].code for s in data.draft.hs_suggestions if s.codes}
    for line in data.draft.lines:
        field = line.fields.get("commodity_code")
        code = _code(field)
        by_suggestion = field is not None and field.decision.chosen_by is ChosenBy.SUGGESTION
        if not by_suggestion and (len(code) == 10 or code in reported):
            continue  # declarable, or HS-01/HS-02 speak for it
        target = f"lines[{line.line_key}].commodity_code"
        suggestion = suggested.get(line.line_key)
        offered = (
            ()
            if suggestion is None
            else (
                CommandTemplate(
                    kind="SetValue",
                    target=target,
                    payload={"value": suggestion},
                    label_key=USE_SUGGESTED_CODE,
                ),
            )
        )
        yield Finding(
            rule_id=rule.rule_id,
            severity=rule.severity,
            targets=(target,),
            observation_ids=ids(field),
            message_key=rule.message_key,
            params={"code": suggestion or "", "description": _description(line)},
            actions=(*offered, *actions(target)),
        )


def taric_not_consulted(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """HS-03: a line's 10-digit code was never checked in TARIC (the lookup failed or wasn't
    made), so the line isn't shown as fine. Info: the code may well be right."""
    consulted = {
        code
        for lookup in data.code_lookups
        for code in (lookup.printed, lookup.code, *(c.code for c in lookup.candidates))
        if code
    }
    for line in data.draft.lines:
        field = line.fields.get("commodity_code")
        code = _code(field)
        if len(code) != 10 or code in consulted:
            continue
        if field is not None and field.decision.chosen_by is ChosenBy.SUGGESTION:
            continue  # HS-00 asks about it
        target = f"lines[{line.line_key}].commodity_code"
        yield Finding(
            rule_id=rule.rule_id,
            severity=rule.severity,
            targets=(target,),
            observation_ids=ids(field),
            message_key=rule.message_key,
            params={"code": code},
            actions=actions(target),
        )


def _code(field: DraftField | None) -> str:
    return _digits(str(field.value)) if field is not None and field.value is not None else ""


def _description(line: GoodsLine) -> str:
    field = line.fields.get("description")
    return str(field.value) if field is not None and field.value is not None else ""
