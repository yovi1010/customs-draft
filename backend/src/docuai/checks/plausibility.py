"""Plausibility rules: a document's gross mass or package count that is wrong on its face.

A misread number often has a tell: more packages than kilograms, a count equal to the
mass, a mass a truck can't carry, or a number that is really the commodity code printed
next to it. Each document's own values are checked (its first value per field); the
limits are rule data (``tolerances.yaml``). The findings are checks: they never block.
"""

from collections.abc import Iterator
from decimal import Decimal

from docuai.checks.catalogue import CheckInput, Rule
from docuai.checks.common import actions, ids
from docuai.core.validators.commodity_code import code_digits, has_code_shape, whole_digits
from docuai.draft.findings import Finding
from docuai.draft.model import DraftField, ImportDeclarationDraft

_MIN_CODE_DIGITS = 4  # a heading; shorter codes match too many ordinary numbers


def per_document(field: DraftField | None) -> dict[str, tuple[str, Decimal]]:
    """Each document's first number for the field, with the document's type."""
    found: dict[str, tuple[str, Decimal]] = {}
    for candidate in field.decision.candidates if field else ():
        if isinstance(candidate.value, Decimal):
            found.setdefault(candidate.document_id, (candidate.doc_type, candidate.value))
    return found


def packet_codes(draft: ImportDeclarationDraft) -> frozenset[str]:
    """The digits of every commodity code a document prints for a goods line."""
    codes = (
        code_digits(str(c.value))
        for line in draft.lines
        if (field := line.fields.get("commodity_code")) is not None
        for c in field.decision.candidates
    )
    return frozenset(c for c in codes if len(c) >= _MIN_CODE_DIGITS)


def _looks_like_code(value: Decimal, lengths: tuple[int, ...], codes: frozenset[str]) -> bool:
    digits = whole_digits(value)
    return digits is not None and (has_code_shape(digits, lengths) or digits in codes)


def gross_mass_implausible(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """MASS-05: a document's gross mass is above what its transport carries, or a code."""
    data_ = data.tolerances.for_rule(rule.rule_id)
    field = data.draft.header.get("gross_mass_kg")
    codes = packet_codes(data.draft)
    for doc_type, kg in per_document(field).values():
        if doc_type not in data_.document_types:
            continue
        limit = data_.maximum.get(doc_type)
        if limit is not None and kg > limit:
            reason = "limit"
        elif _looks_like_code(kg, data_.code_digits, codes):
            reason = "code"
        else:
            continue
        yield Finding(
            rule_id=rule.rule_id,
            severity=rule.severity,
            targets=("header.gross_mass_kg",),
            observation_ids=ids(field),
            message_key=rule.message_key,
            params={
                "value": str(kg),
                "type": doc_type,
                "reason": reason,
                "limit": str(limit or ""),
            },
            actions=actions("header.gross_mass_kg"),
        )
        return


def packages_implausible(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """PKG-03: a document's package count is a code, equals its gross mass, or its
    packages would each weigh less than the least plausible package."""
    data_ = data.tolerances.for_rule(rule.rule_id)
    field = data.draft.header.get("packages_count")
    mass_field = data.draft.header.get("gross_mass_kg")
    masses = {k: v for k, v in per_document(mass_field).items() if v[1] > 0}  # 0 is no reading
    codes = packet_codes(data.draft)
    for document_id, (doc_type, count) in per_document(field).items():
        if doc_type not in data_.document_types or count <= 0:
            continue
        kg = masses.get(document_id, (doc_type, None))[1]
        targets: tuple[str, ...] = ("header.packages_count",)
        if _looks_like_code(count, data_.code_digits, codes):
            reason = "code"
        elif kg is not None and count == kg:
            reason, targets = "same", (*targets, "header.gross_mass_kg")
        elif kg is not None and kg < count * data_.per_package:
            reason = "light"
        else:
            continue
        yield Finding(
            rule_id=rule.rule_id,
            severity=rule.severity,
            targets=targets,
            observation_ids=ids(field, mass_field) if kg is not None else ids(field),
            message_key=rule.message_key,
            params={
                "count": str(count),
                "mass": "" if kg is None else str(kg),
                "type": doc_type,
                "reason": reason,
                "per_package": str(data_.per_package),
            },
            actions=actions("header.packages_count"),
        )
        return
