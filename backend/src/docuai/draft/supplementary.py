"""Projection step 6: supplementary units derived from the line quantity. Pure; code decides.

When TARIC requires a supplementary unit for a line's code, the value is read from the
line's quantity (in a unit supplementary.yaml lists for it) or its net mass. A value a
document states is kept. This runs on the machine draft, before commands, so a user's
entry wins; the lines that need a unit are returned for SUP-01 and the export.
"""

from collections.abc import Mapping, Sequence
from decimal import Decimal
from importlib.resources import files

import yaml
from pydantic import BaseModel, ConfigDict

from docuai.draft.model import (
    ChosenBy,
    DraftField,
    FieldDecision,
    FieldStatus,
    GoodsLine,
    ImportDeclarationDraft,
)
from docuai.draft.taric import SupplementaryNeed, SupplementaryUnit

RULE = "derived:supplementary_unit"


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class UnitSource(_Frozen):
    quantity: Mapping[str, Decimal] = {}  # line unit (Rec. 20) -> factor
    net_mass: Decimal | None = None  # factor on the net mass in kg


class SupplementaryRules(_Frozen):
    units: Mapping[str, UnitSource]


def load_supplementary_rules(text: str | None = None) -> SupplementaryRules:
    source = (
        text
        if text is not None
        else files(__package__).joinpath("supplementary.yaml").read_text(encoding="utf-8")
    )
    return SupplementaryRules.model_validate(yaml.safe_load(source))


def derive_supplementary(
    draft: ImportDeclarationDraft,
    units: Sequence[SupplementaryUnit],
    rules: SupplementaryRules,
) -> ImportDeclarationDraft:
    by_code = {u.code: u.unit for u in units if u.unit}
    needs: list[SupplementaryNeed] = []
    lines: list[GoodsLine] = []
    for line in draft.lines:
        unit = by_code.get(_digits(line.fields.get("commodity_code")))
        if unit is None:
            lines.append(line)
            continue
        needs.append(SupplementaryNeed(line_key=line.line_key, unit=unit))
        current = line.fields.get("supplementary_units")
        value = _derived(line, rules.units.get(unit))
        if (current is not None and current.value is not None) or value is None:
            lines.append(line)
            continue
        field = DraftField(
            value=value,
            status=FieldStatus.CHECK,
            decision=FieldDecision(chosen_by=ChosenBy.DERIVED, rule=f"{RULE}:{unit}"),
        )
        lines.append(
            line.model_copy(update={"fields": {**line.fields, "supplementary_units": field}})
        )
    return draft.model_copy(update={"lines": tuple(lines), "supplementary_needs": tuple(needs)})


def _derived(line: GoodsLine, source: UnitSource | None) -> Decimal | None:
    if source is None:
        return None
    quantity, unit = _decimal(line.fields.get("quantity")), _text(line.fields.get("unit"))
    factor = source.quantity.get(unit or "")
    if quantity is not None and factor is not None:
        return (quantity * factor).normalize()
    net = _decimal(line.fields.get("net_mass_kg"))
    if net is not None and source.net_mass is not None:
        return (net * source.net_mass).normalize()
    return None


def _digits(field: DraftField | None) -> str:
    return "".join(ch for ch in str(field.value if field else "") if ch.isdigit())


def _decimal(field: DraftField | None) -> Decimal | None:
    return field.value if field is not None and isinstance(field.value, Decimal) else None


def _text(field: DraftField | None) -> str | None:
    return field.value if field is not None and isinstance(field.value, str) else None
