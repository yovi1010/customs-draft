"""Projection step 3: match rows of other documents to the goods lines (ARCHITECTURE.md §7).

Deterministic. Each row of a non-driver document (a packing list …) goes to the driver
row it resembles most: an equal article number, a similar description (character
trigrams of the folded text without spaces, so "BF 395" meets "BF395"), and an equal net
mass as the tie-breaker. Several rows may go to one line (lots, containers). A row stays
unmatched when it resembles no line enough, when it resembles two lines about equally
(three invoice grades, one packing-list wording: guessing would pile every row on the
first line), or when its description is a total (``total_like`` in matching.yaml).
Thresholds and the stop list are data in matching.yaml.

Matched rows bring their weights and package counts to the line, summed per document
type when there are several (code does the arithmetic, rule 5), their origin and their
commodity code. A sum built from more rows of a type than that type can spread over the
lines (no more rows than lines, yet several on one) is marked "check".
"""

from collections.abc import Iterable, Mapping, Sequence
from decimal import Decimal
from functools import lru_cache
from importlib.resources import files

import yaml
from pydantic import BaseModel, ConfigDict

from docuai.core.text import compact, fold, trigram_similarity
from docuai.draft.model import Candidate, DraftField, FieldStatus
from docuai.draft.slots import RowSlots

ARTICLE_WEIGHT = 1.0
NET_MASS_WEIGHT = 0.25
ADDITIVE_FIELDS = ("net_mass_kg", "gross_mass_kg", "packages_count")
FIRST_FIELDS = ("origin", "commodity_code")  # not additive: the first matched row's, per type
ANY_NUMBER = "#"


class MatchingRules(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: int
    min_description: float
    margin: float
    total_like: tuple[tuple[str, ...], ...]

    def is_total(self, description: str) -> bool:
        words = fold(description).split()
        return any(_starts_with(words, entry) for entry in self.total_like)


@lru_cache(maxsize=1)
def load_matching_rules() -> MatchingRules:
    text = files(__package__).joinpath("matching.yaml").read_text(encoding="utf-8")
    return MatchingRules.model_validate(yaml.safe_load(text))


def match_rows(
    drivers: Sequence[RowSlots], others: Iterable[RowSlots]
) -> dict[str, tuple[RowSlots, ...]]:
    """driver row_id -> the other rows matched to it, in their original order."""
    rules = load_matching_rules()
    matched: dict[str, list[RowSlots]] = {driver.row_id: [] for driver in drivers}
    for row in others:
        if rules.is_total(_raw(row.fields, "description")):
            continue
        scores = sorted(
            (
                (score, index)
                for index, driver in enumerate(drivers)
                if (score := _score(row, driver, rules.min_description)) is not None
            ),
            key=lambda item: (-item[0], item[1]),
        )
        if not scores or (len(scores) > 1 and scores[0][0] - scores[1][0] < rules.margin):
            continue
        matched[drivers[scores[0][1]].row_id].append(row)
    return {row_id: tuple(rows) for row_id, rows in matched.items()}


def crowded_types(
    matched: Mapping[str, Sequence[RowSlots]], others: Iterable[RowSlots]
) -> dict[str, frozenset[str]]:
    """driver row_id -> the document types whose rows on it are more than expected: the type
    has no more rows than there are lines, yet several of them went to this one line."""
    rules = load_matching_rules()
    counts: dict[str, int] = {}
    for row in others:
        if not rules.is_total(_raw(row.fields, "description")):
            counts[row.doc_type] = counts.get(row.doc_type, 0) + 1
    crowded: dict[str, frozenset[str]] = {}
    for row_id, rows in matched.items():
        per_type: dict[str, int] = {}
        for row in rows:
            per_type[row.doc_type] = per_type.get(row.doc_type, 0) + 1
        types = {t for t, n in per_type.items() if n > 1 and counts.get(t, 0) <= len(matched)}
        if types:
            crowded[row_id] = frozenset(types)
    return crowded


def with_crowded_sums(
    fields: Mapping[str, DraftField], doc_types: frozenset[str]
) -> dict[str, DraftField]:
    """Additive fields whose value is a crowded sum: "auto" becomes "check"."""
    result = dict(fields)
    for name in ADDITIVE_FIELDS:
        field = result.get(name)
        candidates = field.decision.candidates if field is not None else ()
        if field is None or field.status is not FieldStatus.AUTO or not candidates:
            continue
        if candidates[0].doc_type in doc_types and len(candidates[0].observation_ids) > 1:
            result[name] = field.model_copy(update={"status": FieldStatus.CHECK})
    return result


def merged_candidates(rows: Sequence[RowSlots]) -> dict[str, tuple[Candidate, ...]]:
    """Additive fields of the matched rows: one candidate per document type, summed."""
    merged: dict[str, tuple[Candidate, ...]] = {}
    for name in ADDITIVE_FIELDS:
        candidates: list[Candidate] = []
        for doc_type in dict.fromkeys(row.doc_type for row in rows):
            firsts = [_first(row.fields, name) for row in rows if row.doc_type == doc_type]
            found = [c for c in firsts if c is not None and isinstance(c.value, Decimal)]
            if found and len(found) == len(firsts):  # no partial totals
                candidates.append(_sum(found))
        if candidates:
            merged[name] = tuple(candidates)
    for name in FIRST_FIELDS:
        per_type: dict[str, Candidate] = {}
        for row in rows:
            first = _first(row.fields, name)
            if first is not None:
                per_type.setdefault(row.doc_type, first)
        if per_type:
            merged[name] = tuple(per_type.values())
    return merged


def _sum(found: Sequence[Candidate]) -> Candidate:
    if len(found) == 1:
        return found[0]
    total = sum((c.value for c in found if isinstance(c.value, Decimal)), Decimal(0))
    return Candidate(
        value=total,
        observation_ids=tuple(oid for c in found for oid in c.observation_ids),
        document_id=found[0].document_id,
        doc_type=found[0].doc_type,
        confidence=min(c.confidence for c in found),
        evidence=None,  # a sum is printed nowhere; its parts are in observation_ids
        verified=all(c.verified for c in found),
        ambiguous_number=any(c.ambiguous_number for c in found),
    )


def _score(row: RowSlots, driver: RowSlots, min_description: float) -> float | None:
    article = _same_text(row.fields, driver.fields, "article_no")
    description = trigram_similarity(
        _text(row.fields, "description"), _text(driver.fields, "description")
    )
    if not article and description < min_description:
        return None
    net_row, net_driver = _first(row.fields, "net_mass_kg"), _first(driver.fields, "net_mass_kg")
    same_net = net_row is not None and net_driver is not None and net_row.value == net_driver.value
    return description + ARTICLE_WEIGHT * article + NET_MASS_WEIGHT * same_net


def _starts_with(words: Sequence[str], entry: Sequence[str]) -> bool:
    if len(words) < len(entry):
        return False
    return all(
        word.isdigit() if expected == ANY_NUMBER else word == expected
        for word, expected in zip(words, entry, strict=False)
    )


def _first(fields: Mapping[str, tuple[Candidate, ...]], name: str) -> Candidate | None:
    found = fields.get(name, ())
    return found[0] if found else None


def _raw(fields: Mapping[str, tuple[Candidate, ...]], name: str) -> str:
    first = _first(fields, name)
    return str(first.value) if first is not None else ""


def _text(fields: Mapping[str, tuple[Candidate, ...]], name: str) -> str:
    return compact(_raw(fields, name))


def _same_text(
    a: Mapping[str, tuple[Candidate, ...]], b: Mapping[str, tuple[Candidate, ...]], name: str
) -> bool:
    left, right = _text(a, name), _text(b, name)
    return bool(left) and left == right
