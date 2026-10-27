"""Projection step 1: the same document twice is used once (finding DOC-06).

A packet can hold the same document twice: an invoice scanned again, a packing list
attached to two e-mails, a national e-invoice classified as the commercial invoice. Used
twice, every row becomes a second goods line or a second share of a matched line, and the
masses, packages and amounts double consistently, so no mass or value check notices.

A later document of the same type is a duplicate of an earlier one when both print the
same number (folded, so "INV-7" meets "INV 7") and their dates don't differ, or when both
have rows, print the same header totals (amount, gross mass, packages) and the same rows.
Equal totals alone are not enough: two containers of one shipment are often loaded to the
same weight and package count with different goods, one packing list each. A duplicate is
not used, and a decision finding says so; a user who sets its type explicitly uses it
again. Two documents of a type that share a number but not a date are both used, with the
same finding, because the user has to decide which one belongs to this import.
"""

from collections import Counter
from collections.abc import Iterable, Set
from dataclasses import dataclass, field

from docuai.core.text import compact
from docuai.draft.documents import DocumentInfo
from docuai.draft.field_keys import ValueKind, spec_for_observation_key
from docuai.draft.model import ActiveDocument, FieldValue
from docuai.draft.slots import normalize
from docuai.facts.observations import Observation

TOTAL_KEYS = ("header.invoice_total", "header.gross_mass_kg", "header.packages_count")


@dataclass
class _Identity:
    number: str = ""
    date: str = ""
    totals: dict[str, FieldValue] = field(default_factory=dict)
    rows: dict[str, dict[str, str]] = field(default_factory=dict)  # row id -> key -> value

    def same_content(self, other: "_Identity") -> bool:
        """Same non-empty header totals and the same rows, in any order."""
        if not self.rows or not self.totals or self.totals != other.totals:
            return False
        return _row_set(self) == _row_set(other)


def mark_duplicates(
    documents: Iterable[ActiveDocument],
    observations: Iterable[Observation],
    infos: Iterable[DocumentInfo],
    typed_by_user: Set[str],
) -> tuple[ActiveDocument, ...]:
    documents = tuple(documents)
    identities = _identities(observations, infos)
    kept: list[ActiveDocument] = []
    marked: dict[str, ActiveDocument] = {}
    for document in documents:
        if not document.usable:
            continue
        mine = identities.get(document.document_id, _Identity())
        if document.document_id not in typed_by_user:
            for earlier in kept:
                if earlier.doc_type != document.doc_type:
                    continue
                twin = _twin(mine, identities.get(earlier.document_id, _Identity()))
                if twin is None:
                    continue
                update = {twin: earlier.document_id}
                marked[document.document_id] = document.model_copy(update=update)
                break
        if document.document_id not in marked or marked[document.document_id].usable:
            kept.append(document)
    return tuple(marked.get(d.document_id, d) for d in documents)


def _twin(mine: _Identity, earlier: _Identity) -> str | None:
    """The ActiveDocument field that links ``mine`` to ``earlier``, or None."""
    if mine.number and mine.number == earlier.number:
        same_date = not mine.date or not earlier.date or mine.date == earlier.date
        return "duplicate_of" if same_date else "same_number_as"
    if mine.same_content(earlier):
        return "duplicate_of"
    return None


def _row_set(identity: _Identity) -> Counter[tuple[tuple[str, str], ...]]:
    return Counter(tuple(sorted(values.items())) for values in identity.rows.values())


def _identities(
    observations: Iterable[Observation], infos: Iterable[DocumentInfo]
) -> dict[str, _Identity]:
    separators = {info.document_id: info.decimal_separator for info in infos}
    found: dict[str, _Identity] = {}
    for observation in observations:
        document_id = observation.source.document_id
        identity = found.setdefault(document_id, _Identity())
        key = observation.field_key
        if key == "document.number" and not identity.number:
            identity.number = compact(observation.raw_value)
        elif key == "document.date" and not identity.date:
            identity.date = compact(observation.raw_value)
        spec = spec_for_observation_key(key)
        if spec is None:
            continue
        value = normalize(spec.kind, observation, separators.get(document_id))
        if value is None:
            continue
        if key in TOTAL_KEYS:
            identity.totals.setdefault(key, value)
        elif observation.row_id is not None and key.startswith("row."):
            text = compact(str(value)) if spec.kind is ValueKind.TEXT else str(value)
            identity.rows.setdefault(observation.row_id, {}).setdefault(key, text)
    return found
