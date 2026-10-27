"""Projection step 7: goods lines grouped into declaration items (ARCHITECTURE.md §6.4, §7).

Lines that share commodity code and origin (and, once known, preference and procedure)
become one item; masses, packages, item price, customs and statistical value and the
additions are summed by code. A line without a
code or an origin can't be grouped safely and stays an item on its own. Amounts in
different currencies are never summed: lines of a USD and a EUR invoice are separate items,
and a line whose currency can't be told stays on its own. Edits stay on the
lines, so regrouping never orphans one. ``SetGrouping(enabled=false)`` turns it off: then
every line is its own item.
"""

from collections.abc import Mapping, Sequence
from decimal import Decimal

from docuai.draft.commands import Command, SetGrouping
from docuai.draft.model import DeclarationItem, DraftField, GoodsLine
from docuai.draft.valuation import Addition, LineValue, Valuation

SUMMED = ("gross_mass_kg", "net_mass_kg", "packages_count", "amount", "supplementary_units")


def grouping_enabled(commands: Sequence[Command]) -> bool:
    enabled = True
    for command in commands:
        if isinstance(command, SetGrouping):
            enabled = command.enabled
    return enabled


def group_lines(
    lines: Sequence[GoodsLine],
    enabled: bool,
    valuation: Valuation | None = None,
    currencies: Mapping[str, str | None] | None = None,
) -> tuple[DeclarationItem, ...]:
    """``currencies``: each line's currency (draft/currency.py); none given, one currency."""
    values = {v.line_key: v for v in valuation.lines} if valuation is not None else {}
    found = currencies or {}
    any_known = any(found.values())
    groups: dict[tuple[str, str, str | None] | str, list[GoodsLine]] = {}
    for line in lines:
        code, origin = _text(line.fields.get("commodity_code")), _text(line.fields.get("origin"))
        currency = found.get(line.line_key)
        safe = enabled and code and origin and (currency is not None or not any_known)
        key: tuple[str, str, str | None] | str = (
            (code, origin, currency) if safe and code and origin else line.line_key
        )
        groups.setdefault(key, []).append(line)
    return tuple(
        _item(number, members, values, found.get(members[0].line_key))
        for number, members in enumerate(groups.values(), 1)
    )


def _item(
    number: int, members: list[GoodsLine], values: dict[str, LineValue], currency: str | None
) -> DeclarationItem:
    valued = [values[m.line_key] for m in members if m.line_key in values]
    complete = len(valued) == len(members)
    first = members[0].fields
    descriptions = list(
        dict.fromkeys(d for m in members if (d := _text(m.fields.get("description"))))
    )
    sums = {name: _sum(members, name) for name in SUMMED}
    return DeclarationItem(
        number=number,
        line_keys=tuple(m.line_key for m in members),
        commodity_code=_text(first.get("commodity_code")),
        origin=_text(first.get("origin")),
        description="; ".join(descriptions) or None,
        gross_mass_kg=sums["gross_mass_kg"],
        net_mass_kg=sums["net_mass_kg"],
        packages_count=sums["packages_count"],
        amount=sums["amount"],
        currency=currency,
        supplementary_units=sums["supplementary_units"],
        customs_value=sum((v.customs_value for v in valued), Decimal(0)) if complete else None,
        statistical_value=(
            sum((v.statistical_value for v in valued), Decimal(0)) if complete else None
        ),
        additions=_additions(valued) if complete else (),
    )


def _additions(values: list[LineValue]) -> tuple[Addition, ...]:
    summed: dict[tuple[str, str], Addition] = {}
    for addition in (a for v in values for a in v.additions):
        key = (addition.code, addition.kind)
        before = summed.get(key)
        amount = addition.amount + (before.amount if before is not None else Decimal(0))
        summed[key] = addition.model_copy(update={"amount": amount})
    return tuple(summed.values())


def _sum(members: list[GoodsLine], name: str) -> Decimal | None:
    """The sum when every line has the value; otherwise unknown, not a partial total."""
    values = [_decimal(m.fields.get(name)) for m in members]
    if any(v is None for v in values):
        return None
    return sum((v for v in values if v is not None), Decimal(0))


def _text(field: DraftField | None) -> str | None:
    return str(field.value) if field is not None and field.value is not None else None


def _decimal(field: DraftField | None) -> Decimal | None:
    return field.value if field is not None and isinstance(field.value, Decimal) else None
