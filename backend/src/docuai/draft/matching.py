"""Projection step 3: match rows of other documents to the goods lines (ARCHITECTURE.md §7).

Deterministic. Each row of a non-driver document (a packing list …) goes to the driver
row it resembles most: an equal article number, a similar description (character
trigrams of the folded text without spaces, so "BF 395" meets "BF395"), and an equal net
mass as the tie-breaker. Several rows may go to one line (lots, containers); a row that
resembles no line enough (e.g. "ON 17 PALLETS") stays unmatched.

Matched rows bring their weights and package counts to the line, summed per document
type when there are several (code does the arithmetic, rule 5), their origin and their
commodity code.
"""

from collections.abc import Iterable, Mapping, Sequence
from decimal import Decimal

from docuai.core.text import compact, trigram_similarity
from docuai.draft.model import Candidate
from docuai.draft.slots import RowSlots

MIN_DESCRIPTION = 0.2  # trigram similarity below which a description says nothing
ARTICLE_WEIGHT = 1.0
NET_MASS_WEIGHT = 0.25
ADDITIVE_FIELDS = ("net_mass_kg", "gross_mass_kg", "packages_count")
FIRST_FIELDS = ("origin", "commodity_code")  # not additive: the first matched row's, per type


def match_rows(
    drivers: Sequence[RowSlots], others: Iterable[RowSlots]
) -> dict[str, tuple[RowSlots, ...]]:
    """driver row_id -> the other rows matched to it, in their original order."""
    matched: dict[str, list[RowSlots]] = {driver.row_id: [] for driver in drivers}
    for row in others:
        best: tuple[float, int] | None = None
        for index, driver in enumerate(drivers):
            score = _score(row, driver)
            if score is not None and (best is None or score > best[0]):
                best = (score, index)
        if best is not None:
            matched[drivers[best[1]].row_id].append(row)
    return {row_id: tuple(rows) for row_id, rows in matched.items()}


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


def _score(row: RowSlots, driver: RowSlots) -> float | None:
    article = _same_text(row.fields, driver.fields, "article_no")
    description = trigram_similarity(
        _text(row.fields, "description"), _text(driver.fields, "description")
    )
    if not article and description < MIN_DESCRIPTION:
        return None
    net_row, net_driver = _first(row.fields, "net_mass_kg"), _first(driver.fields, "net_mass_kg")
    same_net = net_row is not None and net_driver is not None and net_row.value == net_driver.value
    return description + ARTICLE_WEIGHT * article + NET_MASS_WEIGHT * same_net


def _first(fields: Mapping[str, tuple[Candidate, ...]], name: str) -> Candidate | None:
    found = fields.get(name, ())
    return found[0] if found else None


def _text(fields: Mapping[str, tuple[Candidate, ...]], name: str) -> str:
    first = _first(fields, name)
    return compact(str(first.value)) if first is not None else ""


def _same_text(
    a: Mapping[str, tuple[Candidate, ...]], b: Mapping[str, tuple[Candidate, ...]], name: str
) -> bool:
    left, right = _text(a, name), _text(b, name)
    return bool(left) and left == right
