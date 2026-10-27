"""Projection step 4: choose a value per field from the precedence table (§7, §9.2)."""

from collections.abc import Mapping, Sequence
from decimal import Decimal
from importlib.resources import files
from typing import Self

import yaml
from pydantic import BaseModel, ConfigDict, model_validator

from docuai.draft.field_keys import HEADER_FIELDS, LINE_FIELDS, is_registered
from docuai.draft.lines import driver_rows
from docuai.draft.matching import (
    crowded_types,
    match_rows,
    merged_candidates,
    with_crowded_sums,
)
from docuai.draft.model import (
    Candidate,
    ChosenBy,
    DraftField,
    FieldDecision,
    FieldStatus,
    GoodsLine,
    ImportDeclarationDraft,
    RowRef,
)
from docuai.draft.slots import RowSlots, Slots


class PrecedenceGroup(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    order: tuple[str, ...]
    fields: tuple[str, ...]
    # Only the listed document types may supply these fields (e.g. A.TR is no proof of origin).
    only_listed: bool = False
    # Only the best-ranked document type that gives a value supplies it: lower-ranked ones
    # fill a gap but never contest it (a transit declaration's code vs the invoice's).
    fill_only: bool = False


class PrecedenceTable(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: int
    check_below_confidence: Decimal
    line_drivers: tuple[str, ...]
    default_order: tuple[str, ...]
    groups: Mapping[str, PrecedenceGroup]

    @model_validator(mode="after")
    def _check_fields(self) -> Self:
        seen: set[str] = set()
        for name, group in self.groups.items():
            for key in group.fields:
                if not is_registered(key):
                    raise ValueError(f"precedence group {name}: unknown field {key}")
                if key in seen:
                    raise ValueError(f"precedence: {key} is in more than one group")
                seen.add(key)
        return self

    def admitted(self, field_key: str, candidates: Sequence[Candidate]) -> tuple[Candidate, ...]:
        for group in self.groups.values():
            if field_key not in group.fields:
                continue
            if group.only_listed:
                candidates = tuple(c for c in candidates if c.doc_type in group.order)
            if group.fill_only and candidates:
                rank = {doc_type: index for index, doc_type in enumerate(group.order)}
                best = min(rank.get(c.doc_type, len(rank)) for c in candidates)
                candidates = tuple(c for c in candidates if rank.get(c.doc_type, len(rank)) == best)
        return tuple(candidates)

    def order_for(self, field_key: str) -> tuple[str, ...]:
        for group in self.groups.values():
            if field_key in group.fields:
                return group.order
        return self.default_order


def load_precedence(text: str | None = None) -> PrecedenceTable:
    """Parse the table; by default the bundled ``precedence.yaml``. Called outside project()."""
    source = (
        text
        if text is not None
        else files(__package__).joinpath("precedence.yaml").read_text(encoding="utf-8")
    )
    return PrecedenceTable.model_validate(yaml.safe_load(source))


def choose(
    candidates: Sequence[Candidate], order: Sequence[str], check_below: Decimal
) -> DraftField:
    """Rank candidates by document type order; disagreement makes the field a decision."""
    if not candidates:
        return DraftField()
    ranked = sorted(
        enumerate(candidates),
        key=lambda item: (
            order.index(item[1].doc_type) if item[1].doc_type in order else len(order),
            -item[1].confidence,
            item[0],
        ),
    )
    ordered = tuple(candidate for _, candidate in ranked)
    chosen = ordered[0]
    if len({candidate.value for candidate in ordered}) > 1:
        status = FieldStatus.DECISION
    elif chosen.confidence < check_below or chosen.remembered:
        status = FieldStatus.CHECK
    else:
        status = FieldStatus.AUTO
    if chosen.remembered:  # the document's term, read through what the company decided before
        decision = FieldDecision(
            candidates=ordered, chosen_by=ChosenBy.MEMORY, rule=f"company_memory:{chosen.doc_type}"
        )
    else:
        decision = FieldDecision(
            candidates=ordered, chosen_by=ChosenBy.RULE, rule=f"precedence:{chosen.doc_type}"
        )
    return DraftField(value=chosen.value, status=status, decision=decision)


def machine_draft(slots: Slots, table: PrecedenceTable) -> ImportDeclarationDraft:
    """The draft as the documents say, before any user command."""
    threshold = table.check_below_confidence
    header = {
        spec.name: choose(
            table.admitted(spec.observation_key, slots.header.get(spec.name, ())),
            table.order_for(spec.observation_key),
            threshold,
        )
        for spec in HEADER_FIELDS
    }
    drivers = driver_rows(slots, table.line_drivers)
    driver_ids = {row.row_id for row in drivers}
    others = tuple(row for row in slots.rows if row.row_id not in driver_ids)
    matched = match_rows(drivers, others)
    crowded = crowded_types(matched, others)
    taken = {r.row_id for rows in matched.values() for r in rows}
    unmatched = tuple(
        _ref(row) for row in slots.rows if row.row_id not in driver_ids and row.row_id not in taken
    )
    lines = []
    for row in drivers:
        extra = merged_candidates(matched[row.row_id])
        extra = {**extra, "origin": (*extra.get("origin", ()), *slots.document_origins)}
        fields = {
            spec.name: choose(
                table.admitted(
                    spec.observation_key,
                    (*row.fields.get(spec.name, ()), *extra.get(spec.name, ())),
                ),
                table.order_for(spec.observation_key),
                threshold,
            )
            for spec in LINE_FIELDS
        }
        if row.row_id in crowded:
            fields = with_crowded_sums(fields, crowded[row.row_id])
        lines.append(
            GoodsLine(
                line_key=row.row_id,
                source_document_id=row.document_id,
                fields=fields,
                matched_rows=tuple(_ref(r) for r in matched[row.row_id]),
            )
        )
    return ImportDeclarationDraft(header=header, lines=tuple(lines), unmatched_rows=unmatched)


def _ref(row: RowSlots) -> RowRef:
    description = row.fields.get("description", ())
    return RowRef(
        row_id=row.row_id,
        document_id=row.document_id,
        doc_type=row.doc_type,
        description=str(description[0].value) if description else None,
    )
