"""What the Excel and PDF exports print (ARCHITECTURE.md §5.3): the draft as five tables.

Declaration header (value, status, source), goods lines, the value ledger per line (item
price, rate, additions, customs and statistical value, the indicative duty), documents, and
the cover sheet of findings (every unresolved one, accepted ones marked). Labels come from
labels.json,
generated from the frontend catalogues (tools/export_labels.py), in bg or en.
"""

import json
from collections.abc import Callable
from decimal import Decimal
from functools import lru_cache
from importlib.resources import files
from typing import Literal

from pydantic import BaseModel, ConfigDict

from docuai.draft.field_keys import HEADER_FIELDS, LINE_FIELDS
from docuai.draft.model import DraftField, DraftState
from docuai.draft.valuation import LineDuty

type Locale = Literal["bg", "en"]
type Cell = str | Decimal | None


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Table(_Model):
    title: str
    columns: tuple[str, ...]
    rows: tuple[tuple[Cell, ...], ...]


class ExportSummary(_Model):
    title: str
    note: str
    no_findings: str
    tables: tuple[Table, ...]  # header, lines, value, documents, findings (always last)


@lru_cache(maxsize=1)
def _labels() -> dict[str, dict[str, str]]:
    text = files(__package__).joinpath("labels.json").read_text(encoding="utf-8")
    loaded: dict[str, dict[str, str]] = json.loads(text)
    return loaded


def label(key: str, locale: Locale) -> str:
    return _labels()[locale].get(key, key)


def summarize(state: DraftState, locale: Locale) -> ExportSummary:
    def t(key: str) -> str:
        return label(key, locale)

    draft = state.draft
    header = Table(
        title=t("export.sheet.header"),
        columns=tuple(t(f"export.column.{c}") for c in ("field", "value", "status", "source")),
        rows=tuple(
            (t(f"field.header.{spec.name}"), *_described(draft.header.get(spec.name), t))
            for spec in HEADER_FIELDS
        ),
    )
    lines = Table(
        title=t("export.sheet.lines"),
        columns=(t("export.column.line"), *(t(f"field.line.{spec.name}") for spec in LINE_FIELDS)),
        rows=tuple(
            (str(n), *(_value(line.fields.get(spec.name)) for spec in LINE_FIELDS))
            for n, line in enumerate(draft.lines, start=1)
        ),
    )
    documents = Table(
        title=t("export.sheet.documents"),
        columns=tuple(
            t(f"export.column.{c}") for c in ("document", "number", "date", "issuer", "amount")
        ),
        rows=tuple(
            (
                t(f"document.type.{d.doc_type}"),
                d.number,
                d.date,
                d.issuer,
                None if d.amount is None else f"{d.amount} {d.currency or ''}".strip(),
            )
            for d in draft.supporting_documents
        ),
    )
    findings = Table(
        title=t("export.sheet.findings"),
        columns=tuple(t(f"export.column.{c}") for c in ("severity", "finding", "target")),
        rows=tuple(
            (
                t(f"severity.{f.severity.value}"),
                t(f"workspace.finding.{f.rule_id}.title") + (" ✓" if f.accepted else ""),
                ", ".join(f.targets),
            )
            for f in state.findings
        ),
    )
    return ExportSummary(
        title=t("export.pdf.title"),
        note=t("export.pdf.notFiling"),
        no_findings=t("export.pdf.noFindings"),
        tables=(header, lines, _value_table(state, t), documents, findings),
    )


VALUE_COLUMNS = (
    "line", "itemPrice", "currency", "rate", "priceNational", "freight", "insurance",
    "customsValue", "statisticalValue", "duty",
)  # fmt: skip


def _value_table(state: DraftState, t: Callable[[str], str]) -> Table:
    valuation = state.draft.valuation
    numbers = {line.line_key: n for n, line in enumerate(state.draft.lines, start=1)}
    duties = {d.line_key: d for d in state.draft.duties}
    rows: list[tuple[Cell, ...]] = []
    for value in valuation.lines if valuation is not None else ():
        added = {kind: sum((a.amount for a in value.additions if a.kind == kind), Decimal(0))
                 for kind in ("freight", "insurance")}  # fmt: skip
        rows.append(
            (
                str(numbers.get(value.line_key, "")),
                value.item_price,
                valuation.invoice_currency if valuation is not None else None,
                valuation.rate.per_eur if valuation is not None and valuation.rate else None,
                value.item_price_national,
                added["freight"] or None,
                added["insurance"] or None,
                value.customs_value,
                value.statistical_value,
                _duty(duties.get(value.line_key)),
            )
        )
    return Table(
        title=t("export.sheet.value"),
        columns=tuple(t(f"export.column.{c}") for c in VALUE_COLUMNS),
        rows=tuple(rows),
    )


def _duty(duty: LineDuty | None) -> Cell:
    """The estimate in euro; the rate as TARIC writes it when there is no amount."""
    if duty is None:
        return None
    return duty.amount if duty.amount is not None else duty.duty_rate


def _value(field: DraftField | None) -> Cell:
    if field is None or field.value is None:
        return None
    return field.value if isinstance(field.value, Decimal) else str(field.value)


def _described(field: DraftField | None, t: Callable[[str], str]) -> tuple[Cell, Cell, Cell]:
    if field is None:
        return None, None, None
    candidates = field.decision.candidates
    source = t(f"document.type.{candidates[0].doc_type}") if candidates else field.decision.rule
    return _value(field), t(f"status.{field.status.value}"), source
