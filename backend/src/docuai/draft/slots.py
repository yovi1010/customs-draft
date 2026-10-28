"""Projection step 2: normalise observations into typed candidates per field (§6.3, §7).

Each observation becomes at most one ``Candidate`` with a normalised value.
Numbers go through ``ExactCustomsNumber`` with the document's decimal separator;
an ambiguous reading ("1.226" with an unknown separator) gives no candidate
rather than a guess. Comparison happens later, and only within one field.

A second reading of a read page (extract/second_look.py) is no candidate: it is compared
here with the first reading, under the same normalisation, and a real difference marks the
candidate (``second_reading``, lower confidence, READ-01). Case, accents, spacing and
punctuation of a name never count, nor does one reading holding the other ("BRT Spa" in
"BRT Spa Fil 166"), nor "22 840" against "22.840,00"; a second reading that can't be read
as a value of its field is no difference.
"""

from collections.abc import Iterable, Mapping
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from docuai.core.countries import country_of_place, place_without_country
from docuai.core.currencies import currency_code
from docuai.core.incoterms import incoterm_code
from docuai.core.numbers import DecimalSeparator, ExactCustomsNumber, number_and_word
from docuai.core.text import compact
from docuai.core.units import UnitFamily, canonical_unit, is_measure, unit_family
from docuai.draft.currency_signs import INFERRED_CONFIDENCE, CurrencySigns, currency_signs
from docuai.draft.documents import DocumentInfo
from docuai.draft.field_keys import (
    FieldSpec,
    Scope,
    ValueKind,
    first_reading_key,
    line_spec,
    spec_for_observation_key,
    spec_for_unit_unread_key,
)
from docuai.draft.memory import CompanyMemory
from docuai.draft.model import (
    ActiveDocument,
    Candidate,
    Evidence,
    EvidencePoint,
    FieldValue,
    SecondReading,
    UnreadValue,
)
from docuai.facts.observations import Observation

_ORIGIN = line_spec("origin")
assert _ORIGIN is not None
ORIGIN: FieldSpec = _ORIGIN
SECOND_READING_CONFIDENCE = Decimal("0.50")  # two readings differ: check it
_TEXT_KINDS = frozenset({ValueKind.TEXT, ValueKind.PLACE})
type _ReadingKey = tuple[str, str, str | None]  # document, field key, row


class RowSlots(BaseModel):
    """Candidates for one source row; ``row_id`` becomes the goods line's ``line_key``."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    row_id: str
    document_id: str
    doc_type: str
    fields: Mapping[str, tuple[Candidate, ...]]
    position: tuple[int, int, int]  # document order, first page, first observation index


class Slots(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    header: Mapping[str, tuple[Candidate, ...]]
    rows: tuple[RowSlots, ...]
    # An origin a document states for all its goods: a candidate for every goods line.
    document_origins: tuple[Candidate, ...] = ()
    # Masses printed in a unit nobody could read: never candidates, shown by MASS-04.
    unread: tuple[UnreadValue, ...] = ()
    # Document values that are no draft field, read differently by a second look (READ-01).
    second_readings: tuple[SecondReading, ...] = ()


def normalize(
    kind: ValueKind, observation: Observation, separator: DecimalSeparator | None
) -> FieldValue | None:
    """Normalise one observed value; a pre-normalised value always uses "." decimals."""
    if observation.normalized_value is not None:
        return normalize_value(kind, observation.normalized_value, ".")
    return normalize_value(kind, observation.raw_value, separator)


def normalize_value(
    kind: ValueKind, text: str, separator: DecimalSeparator | None
) -> FieldValue | None:
    """Normalise a value for its field kind; None when it can't be read unambiguously."""
    text = text.strip()
    if not text:
        return None
    if kind.is_numeric:
        return _number(kind, text, separator)
    if kind is ValueKind.COUNTRY:
        return country_of_place(text)
    if kind is ValueKind.CURRENCY:
        return currency_code(text)
    if kind is ValueKind.INCOTERM:
        return incoterm_code(text)
    if kind is ValueKind.CODE:
        return "".join(text.split()).upper()
    if kind is ValueKind.PLACE:
        return " ".join(place_without_country(text).split()) or None
    if kind is ValueKind.UNIT:
        return canonical_unit(text)
    if kind is ValueKind.PACKAGE_KIND:
        return canonical_unit(text) if unit_family(text) is UnitFamily.PACKAGES else None
    return " ".join(text.split())


def _number(kind: ValueKind, text: str, separator: DecimalSeparator | None) -> Decimal | None:
    """With the document's separator; a number that doesn't fit it but reads only one way
    on its own ("1250.00" in a "1.250,00" document) is read that way. Ambiguous stays None."""
    if kind is ValueKind.COUNT:
        text = _count_number(text)
    value = _parse(text, separator)
    if value is None and separator is not None:
        value = _parse(text, None)
    if value is None or (kind is ValueKind.COUNT and value != value.to_integral_value()):
        return None
    return value


def _count_number(text: str) -> str:
    """A count printed with what it counts ("935 PACKAGES", "40 big bags") is its number;
    one printed with what was weighed or measured ("935 KGS") is no count."""
    split = number_and_word(text)
    if split is None or is_measure(split[1]):
        return text
    return split[0]


def _parse(text: str, separator: DecimalSeparator | None) -> Decimal | None:
    try:
        return ExactCustomsNumber.parse(text, decimal_separator=separator).value
    except ValueError:
        return None


def build_slots(
    observations: Iterable[Observation],
    documents: Iterable[DocumentInfo],
    active: Iterable[ActiveDocument],
    memory: CompanyMemory | None = None,
) -> Slots:
    """Candidates from usable documents only. Unregistered keys are ignored here. A package
    kind the unit tables don't know takes the company's remembered code, if any; a currency
    sign several currencies print is read from its document (draft/currency_signs.py)."""
    memory = memory or CompanyMemory()
    observations = tuple(observations)
    signs = currency_signs(observations)
    info = {doc.document_id: doc for doc in documents}
    usable = [doc for doc in active if doc.usable and doc.document_id in info]
    order = {doc.document_id: index for index, doc in enumerate(usable)}
    doc_type = {doc.document_id: doc.doc_type for doc in usable}

    observations = tuple(observations)
    seconds = {
        _reading_key(o, key): o
        for o in observations
        if (key := first_reading_key(o.field_key)) is not None
    }
    firsts: dict[_ReadingKey, Observation] = {}
    header: dict[str, list[Candidate]] = {}
    rows: dict[str, dict[str, list[Candidate]]] = {}
    row_meta: dict[str, tuple[str, tuple[int, int, int]]] = {}
    document_origins: list[Candidate] = []
    unread: list[UnreadValue] = []
    for index, observation in enumerate(observations):
        document_id = observation.source.document_id
        reading = _reading_key(observation, observation.field_key)
        if document_id in order:
            firsts.setdefault(reading, observation)
        second = seconds.get(reading)
        if observation.field_key == "document.origin" and document_id in order:
            origin = _candidate(
                ORIGIN, observation, info[document_id], doc_type[document_id], second=second
            )
            if origin is not None:
                document_origins.append(origin)
            continue
        if (found := _unread(observation)) is not None and document_id in order:
            unread.append(found)
            continue
        spec = spec_for_observation_key(observation.field_key)
        if document_id not in order or spec is None:
            continue
        candidate = _candidate(
            spec, observation, info[document_id], doc_type[document_id], memory, signs, second
        )
        if candidate is None:
            continue
        if spec.scope is Scope.HEADER:
            header.setdefault(spec.name, []).append(candidate)
        elif observation.row_id is not None:
            rows.setdefault(observation.row_id, {}).setdefault(spec.name, []).append(candidate)
            position = (order[document_id], observation.source.page_number, index)
            known = row_meta.get(observation.row_id)
            if known is None or position < known[1]:
                row_meta[observation.row_id] = (document_id, position)

    return Slots(
        header={name: tuple(found) for name, found in header.items()},
        document_origins=tuple(document_origins),
        unread=tuple(unread),
        second_readings=tuple(
            differs
            for key, second in seconds.items()
            if (first := firsts.get(key)) is not None
            and (differs := _document_reading(first, second)) is not None
        ),
        rows=tuple(
            sorted(
                (
                    RowSlots(
                        row_id=row_id,
                        document_id=row_meta[row_id][0],
                        doc_type=doc_type[row_meta[row_id][0]],
                        fields={name: tuple(found) for name, found in fields.items()},
                        position=row_meta[row_id][1],
                    )
                    for row_id, fields in rows.items()
                ),
                key=lambda row: row.position,
            )
        ),
    )


def _unread(observation: Observation) -> UnreadValue | None:
    """A mass the extractor kept under its unread-unit key (extract/builder.py)."""
    spec = spec_for_unit_unread_key(observation.field_key)
    if spec is None or (spec.scope is Scope.LINE) != (observation.row_id is not None):
        return None
    return UnreadValue(
        field=spec.name,
        row_id=observation.row_id,
        document_id=observation.source.document_id,
        observation_id=observation.observation_id,
        printed=observation.raw_value,
    )


def _candidate(
    spec: FieldSpec,
    observation: Observation,
    document: DocumentInfo,
    doc_type: str,
    memory: CompanyMemory | None = None,
    signs: CurrencySigns | None = None,
    second: Observation | None = None,
) -> Candidate | None:
    value = normalize(spec.kind, observation, document.decimal_separator)
    remembered = False
    confidence = observation.confidence
    if value is None and spec.kind is ValueKind.PACKAGE_KIND and memory is not None:
        value = memory.package_kind(observation.raw_value)
        remembered = value is not None
    if value is None and spec.kind is ValueKind.CURRENCY and signs is not None:
        reading = signs.read(observation.raw_value, document.document_id)
        if reading is not None:
            value = reading.code
            if reading.inferred:
                confidence = min(confidence, INFERRED_CONFIDENCE)
    if value is None:
        return None
    source = observation.source
    other = (
        None
        if second is None
        else second_value(spec.kind, observation, second, document.decimal_separator, value)
    )
    confidence = observation.confidence
    if other is not None:
        confidence = min(confidence, SECOND_READING_CONFIDENCE)
    return Candidate(
        value=value,
        observation_ids=(observation.observation_id,),
        document_id=document.document_id,
        doc_type=doc_type,
        confidence=confidence,
        evidence=Evidence(
            file_sha256=source.file_sha256,
            page_number=source.page_number,
            polygon=tuple(EvidencePoint(x=x, y=y) for x, y in source.polygon or ()),
            printed=observation.raw_value,
        ),
        remembered=remembered,
        verified=observation.verified,
        ambiguous_number=observation.ambiguous_number,
        second_reading=other,
    )


def _reading_key(observation: Observation, field_key: str) -> _ReadingKey:
    return (observation.source.document_id, field_key, observation.row_id)


def second_value(
    kind: ValueKind,
    first: Observation,
    second: Observation,
    separator: DecimalSeparator | None,
    first_value: FieldValue,
) -> FieldValue | None:
    """The second reading as a value of the field when it differs from the first reading;
    None when both read the same. ``first_value`` is the candidate made of ``first`` (a
    mass converted to kg): a numeric second reading gets the same conversion."""
    if kind in _TEXT_KINDS:
        if _same_text(first.raw_value, second.raw_value):
            return None
        return normalize_value(kind, second.raw_value, separator)
    printed = normalize_value(kind, first.raw_value, separator)
    read = normalize_value(kind, second.raw_value, separator)
    if read is None or printed is None or read == printed:
        return None
    if printed == first_value or not isinstance(read, Decimal):
        return read
    if isinstance(printed, Decimal) and isinstance(first_value, Decimal) and printed != 0:
        return (read * first_value / printed).normalize()  # the first reading's unit factor
    return None


def _document_reading(first: Observation, second: Observation) -> SecondReading | None:
    """A document value that is no candidate (a CMR's shipper or consignee), read twice.
    The origin is a candidate for every goods line, so it is compared there."""
    key = first.field_key
    if not key.startswith("document.") or key == "document.origin":
        return None
    if _same_text(first.raw_value, second.raw_value):
        return None
    return SecondReading(
        document_id=first.source.document_id,
        field=key.removeprefix("document."),
        first=first.raw_value,
        second=second.raw_value,
        observation_ids=(first.observation_id, second.observation_id),
    )


def _same_text(first: str, second: str) -> bool:
    """Two readings of a name agree when one holds the other once case, accents, spacing and
    punctuation are folded away: "BRT Spa" and "BRT SpA Fil. 166" are one company, read with
    less or more of its box."""
    a, b = compact(first), compact(second)
    return a in b or b in a
