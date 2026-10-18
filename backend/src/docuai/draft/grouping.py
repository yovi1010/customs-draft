"""Projection step 7: goods lines grouped into declaration items (ARCHITECTURE.md §6.4, §7).

Lines that share commodity code and origin (and, once known, preference and procedure)
become one item; masses, packages and item price are summed by code. A line without a
code or an origin can't be grouped safely and stays an item on its own. Edits stay on the
lines, so regrouping never orphans one. ``SetGrouping(enabled=false)`` turns it off: then
every line is its own item.
"""

from collections.abc import Sequence
from decimal import Decimal

from docuai.draft.commands import Command, SetGrouping
from docuai.draft.model import DeclarationItem, DraftField, GoodsLine

SUMMED = ("gross_mass_kg", "net_mass_kg", "packages_count", "amount")


def grouping_enabled(commands: Sequence[Command]) -> bool:
    enabled = True
    for command in commands:
        if isinstance(command, SetGrouping):
            enabled = command.enabled
    return enabled


def group_lines(lines: Sequence[GoodsLine], enabled: bool) -> tuple[DeclarationItem, ...]:
    groups: dict[tuple[str, str] | str, list[GoodsLine]] = {}
    for line in lines:
        code, origin = _text(line.fields.get("commodity_code")), _text(line.fields.get("origin"))
        key: tuple[str, str] | str = (
            (code, origin) if enabled and code and origin else line.line_key
        )
        groups.setdefault(key, []).append(line)
    return tuple(_item(number, members) for number, members in enumerate(groups.values(), 1))


def _item(number: int, members: list[GoodsLine]) -> DeclarationItem:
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
    )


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
