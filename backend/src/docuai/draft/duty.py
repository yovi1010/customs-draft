"""Projection step 6: the indicative duty estimate per line. Pure; code decides.

Informational only: MISV computes the real duty, and the XML carries none (ARCHITECTURE.md
§11). For each line the TARIC measures of its code and origin are read: a preference
(duty.yaml) applies when its proof is among the documents for the line (``line_documents``:
a proof of origin stating the line's origin, for its invoice), otherwise the third-country
duty. When several apply, the lowest ad valorem rate is used. Only an ad
valorem rate gives an amount (customs value times rate); a specific or compound duty is shown
as TARIC writes it, without an amount. Anti-dumping, additional duties and rates for one
producer (an additional code) are not computed, but listed per line (DUTY-01).
"""

from collections.abc import Mapping, Sequence
from decimal import Decimal
from importlib.resources import files

import yaml
from pydantic import BaseModel, ConfigDict

from docuai.draft.derived import CENT
from docuai.draft.model import DraftField, ImportDeclarationDraft
from docuai.draft.taric import Measure, MeasureSet
from docuai.draft.valuation import FurtherMeasure, LineDuty


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class DutyRules(_Frozen):
    third_country: tuple[str, ...]
    preferences: Mapping[str, tuple[str, ...]]  # measure type -> proof document types
    further: tuple[str, ...] = ()  # duty measure types not computed, named (DUTY-01)
    names: Mapping[str, str] = {}  # measure type -> name for DUTY-01


def further_measures(
    draft: ImportDeclarationDraft, measure_sets: Sequence[MeasureSet], rules: DutyRules
) -> tuple[FurtherMeasure, ...]:
    """The duty measures of each line's code and origin that the estimate leaves out: the
    ``further`` types, and estimated types with an additional code. Never hidden."""
    by_key = {(m.code, m.origin): m for m in measure_sets}
    estimated = {*rules.third_country, *rules.preferences}
    found = []
    for line in draft.lines:
        code = _digits(line.fields.get("commodity_code"))
        measure_set = by_key.get((code, _text(line.fields.get("origin")) or ""))
        for measure in measure_set.measures if measure_set is not None else ():
            kind = measure.measure_type
            if kind in rules.further or (kind in estimated and measure.additional_code):
                found.append(
                    FurtherMeasure(
                        line_key=line.line_key,
                        measure_type=kind,
                        name=rules.names.get(kind) or measure.description,
                        duty_rate=measure.duty_rate,
                        additional_code=measure.additional_code,
                    )
                )
    return tuple(found)


def load_duty_rules(text: str | None = None) -> DutyRules:
    source = (
        text
        if text is not None
        else files(__package__).joinpath("duty.yaml").read_text(encoding="utf-8")
    )
    return DutyRules.model_validate(yaml.safe_load(source))


def estimate_duty(
    draft: ImportDeclarationDraft, measure_sets: Sequence[MeasureSet], rules: DutyRules
) -> tuple[LineDuty, ...]:
    by_key = {(m.code, m.origin): m for m in measure_sets}
    proofs: dict[str, set[str]] = {}
    for document in draft.line_documents:
        proofs.setdefault(document.line_key, set()).add(document.doc_type)
    values = {v.line_key: v.customs_value for v in draft.valuation.lines} if draft.valuation else {}
    found = []
    for line in draft.lines:
        code = _digits(line.fields.get("commodity_code"))
        origin = _text(line.fields.get("origin"))
        measure_set = by_key.get((code, origin or ""))
        if measure_set is None:
            continue
        chosen = _choose(measure_set.measures, proofs.get(line.line_key, set()), rules)
        if chosen is None:
            continue
        measure, preference = chosen
        value = values.get(line.line_key)
        percent = measure.ad_valorem_percent
        amount = (
            (value * percent / 100).quantize(CENT)
            if value is not None and percent is not None
            else None
        )
        found.append(
            LineDuty(
                line_key=line.line_key,
                measure_type=measure.measure_type,
                description=measure.description,
                duty_rate=measure.duty_rate,
                percent=percent,
                preference=preference,
                amount=amount,
            )
        )
    return tuple(found)


def _choose(
    measures: Sequence[Measure], proofs: set[str], rules: DutyRules
) -> tuple[Measure, bool] | None:
    preferential = [
        m for m in measures
        if not m.additional_code and proofs & set(rules.preferences.get(m.measure_type, ()))
    ]  # fmt: skip
    standard = [
        m for m in measures if m.measure_type in rules.third_country and not m.additional_code
    ]
    for candidates, preference in ((preferential, True), (standard, False)):
        if candidates:
            return min(candidates, key=_rank), preference
    return None


def _rank(measure: Measure) -> tuple[int, Decimal]:
    """Ad valorem rates first, lowest first; a specific duty only when nothing else applies."""
    percent = measure.ad_valorem_percent
    return (0, percent) if percent is not None else (1, Decimal(0))


def _digits(field: DraftField | None) -> str:
    return "".join(ch for ch in str(field.value if field else "") if ch.isdigit())


def _text(field: DraftField | None) -> str | None:
    return field.value if field is not None and isinstance(field.value, str) else None
