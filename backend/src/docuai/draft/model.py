"""The import declaration draft: the output of project() (ARCHITECTURE.md §6.4).

Every field carries its value, its status and the decision behind it. Header
and line fields are keyed by registry name (draft/field_keys.py), so targets,
commands and corpus expectations all use the same names.
"""

from collections.abc import Mapping
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from docuai.draft.findings import Finding
from docuai.draft.hs import HsSuggestion
from docuai.draft.taric import DocumentRequirement, ItemDocument, SupplementaryNeed
from docuai.draft.valuation import (
    Addition,
    FurtherMeasure,
    LineDuty,
    ServiceCharge,
    Valuation,
    VatBase,
)

# Numeric kinds hold Decimal (never float); everything else holds a normalised string.
type FieldValue = Decimal | str


class FieldStatus(StrEnum):
    AUTO = "auto"  # confident, from a source or a rule
    CHECK = "check"  # worth a glance: low confidence, suggestion, unclear reading
    DECISION = "decision"  # sources disagree; the draft picked one by precedence
    EDITED = "edited"  # set by a user command
    MISSING = "missing"


class ChosenBy(StrEnum):
    RULE = "rule"  # precedence or another catalogue rule picked a candidate
    USER_COMMAND = "user_command"
    DERIVED = "derived"  # computed from other fields (totals, conversions)
    SUGGESTION = "suggestion"  # an HS suggestion for an empty commodity code (draft/hs.py)
    MEMORY = "company_memory"  # a term the company's users mapped before (draft/memory.py)
    DEFAULT = "default"  # declaration template default
    NO_SOURCE = "no_source"


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class EvidencePoint(_Frozen):
    x: float
    y: float


class Evidence(_Frozen):
    """Where a candidate is printed, for the inspector's page view (ARCHITECTURE.md §5.6).

    ``polygon`` is normalised 0..1 in the page's unrotated space; empty when the provider
    gave no geometry. ``printed`` is the text alternative to the highlight (DESIGN.md §10).
    """

    file_sha256: str
    page_number: int
    polygon: tuple[EvidencePoint, ...] = ()
    printed: str


class Candidate(_Frozen):
    """One source's normalised value for a field."""

    value: FieldValue
    observation_ids: tuple[str, ...]
    document_id: str
    doc_type: str
    confidence: Decimal
    evidence: Evidence | None = None
    remembered: bool = False  # the printed term's value comes from company memory
    verified: bool = True  # the cited line prints the value (CIT-01 when it doesn't)
    ambiguous_number: bool = False  # "22.000" read one of two ways (NUM-01)
    # A second look at the page read another value (READ-01): that value, for this field.
    second_reading: FieldValue | None = None


class FieldDecision(_Frozen):
    candidates: tuple[Candidate, ...] = ()
    chosen_by: ChosenBy = ChosenBy.NO_SOURCE
    rule: str | None = None  # e.g. "precedence:packing_list"
    command_id: str | None = None
    finding_ids: tuple[str, ...] = ()


class DraftField(_Frozen):
    value: FieldValue | None = None
    status: FieldStatus = FieldStatus.MISSING
    decision: FieldDecision = FieldDecision()


class RowRef(_Frozen):
    """A row of another document, as the matcher saw it (draft/matching.py)."""

    row_id: str
    document_id: str
    doc_type: str
    description: str | None = None


class GoodsLine(_Frozen):
    """One driver row (normally an invoice row). Line commands target ``line_key``."""

    line_key: str
    source_document_id: str | None  # None for manually added lines
    fields: Mapping[str, DraftField]
    matched_rows: tuple[RowRef, ...] = ()  # rows of other documents describing this line


class UnreadValue(_Frozen):
    """A value printed in a unit nobody could read: shown (MASS-04), never converted."""

    field: str  # registry name, e.g. "net_mass_kg"
    row_id: str | None  # None for a header field
    document_id: str
    observation_id: str
    printed: str  # number and unit, as printed


class SecondReading(_Frozen):
    """A document value that is no draft field (a CMR's consignee) read differently by a
    second look at the page (READ-01)."""

    document_id: str
    field: str  # the document key without its prefix, e.g. "consignee"
    first: str  # as the extraction read it
    second: str  # as the second look read it
    observation_ids: tuple[str, ...]


class FileFailure(_Frozen):
    """A file that was stored and opened, but OCR or segmentation failed (DOC-04)."""

    name: str
    reason: str


class UpstreamKind(StrEnum):
    PURCHASE = "purchase"  # its buyer sells the goods on another invoice of the packet
    LEG = "leg"  # an earlier leg of transport, before the one that enters the territory


class ActiveDocument(_Frozen):
    """A document after document commands (type fixes, exclusions) are applied."""

    document_id: str
    doc_type: str
    excluded: bool = False
    superseded_by: str | None = None
    upstream_of: str | None = None  # an earlier purchase or leg in the chain (draft/upstream.py)
    upstream_kind: UpstreamKind | None = None  # which of the two, when upstream_of is set
    duplicate_of: str | None = None  # the same document again, not used (draft/duplicates.py)
    same_number_as: str | None = None  # another document of its type with its number, still used
    error: str | None = None  # reading it failed, so it gave no values (DOC-05)

    @property
    def usable(self) -> bool:
        return (
            not self.excluded
            and self.superseded_by is None
            and self.upstream_of is None
            and self.duplicate_of is None
        )


class OutcomeStatus(StrEnum):
    APPLIED = "applied"
    ORPHANED = "orphaned"  # the target no longer exists; the command is kept (CMD-01)
    NOOP = "noop"  # accepted, but changes no value (e.g. AcceptFinding, MarkReviewed)
    INVALID = "invalid"  # the value can't be read for this field; nothing changes


class CommandOutcome(_Frozen):
    """What projecting one command did. Checks turn these into CMD-01 / CMD-02 findings."""

    command_id: str
    kind: str
    target: str
    status: OutcomeStatus
    before: str | None = None  # what the user saw when they issued the command
    machine_value: FieldValue | None = None  # what the documents say now
    stale: bool = False  # machine_value no longer matches before


class SupportingDocument(_Frozen):
    """Key fields of a tier-2 document: the declaration's document list (M3) and checks."""

    document_id: str
    doc_type: str
    number: str | None = None
    date: str | None = None
    issuer: str | None = None
    amount: Decimal | None = None
    currency: str | None = None
    origins: tuple[str, ...] = ()  # the origins it states (ISO 3166), for proofs of origin
    invoices: tuple[str, ...] = ()  # the invoice documents it is for; () means every line


class OriginStatement(_Frozen):
    """An origin text printed on a document, and whether it is an invoice declaration
    (draft/origin_proofs.py). Only a declaration becomes a proof of origin (ORG-03)."""

    document_id: str
    text: str
    observation_ids: tuple[str, ...]
    declaration: bool


class LineDocument(_Frozen):
    """A supporting document that applies to one line: for a proof of origin, it states the
    line's origin and is for the line's invoice (draft/origin_proofs.py)."""

    line_key: str
    document_id: str
    doc_type: str


class DeclarationItem(_Frozen):
    """Goods lines grouped for the declaration (draft/grouping.py, projection step 7)."""

    number: int
    line_keys: tuple[str, ...]  # the item's identity (§6.4)
    commodity_code: str | None
    origin: str | None
    description: str | None
    gross_mass_kg: Decimal | None
    net_mass_kg: Decimal | None
    packages_count: Decimal | None
    amount: Decimal | None
    currency: str | None = None  # of ``amount``: the lines' invoice currency
    supplementary_units: Decimal | None = None
    customs_value: Decimal | None = None  # national currency (draft/value.py)
    statistical_value: Decimal | None = None
    additions: tuple[Addition, ...] = ()  # summed per code and kind
    documents: tuple[ItemDocument, ...] = ()  # documents meeting TARIC conditions (DE 12 03)


class ImportDeclarationDraft(_Frozen):
    header: Mapping[str, DraftField]
    lines: tuple[GoodsLine, ...]
    unmatched_rows: tuple[RowRef, ...] = ()  # rows of other documents no line took
    supporting_documents: tuple[SupportingDocument, ...] = ()
    origin_statements: tuple[OriginStatement, ...] = ()  # origin texts on invoices (ORG-03)
    line_documents: tuple[LineDocument, ...] = ()  # step 6: the documents each line may use
    service_charges: tuple[ServiceCharge, ...] = ()  # service lines of service invoices
    items: tuple[DeclarationItem, ...] = ()  # step 7
    valuation: Valuation | None = None  # step 6, after commands (draft/value.py)
    duties: tuple[LineDuty, ...] = ()  # step 6, indicative (draft/duty.py)
    further_measures: tuple[FurtherMeasure, ...] = ()  # step 6: duties not estimated (DUTY-01)
    vat_base: VatBase | None = None  # step 6, indicative (draft/vat.py)
    supplementary_needs: tuple[SupplementaryNeed, ...] = ()  # step 6 (draft/supplementary.py)
    document_requirements: tuple[DocumentRequirement, ...] = ()  # step 7 (draft/conditions.py)
    hs_suggestions: tuple[HsSuggestion, ...] = ()  # alternatives for the inspector

    def line(self, line_key: str) -> GoodsLine | None:
        return next((line for line in self.lines if line.line_key == line_key), None)


class DraftState(_Frozen):
    draft: ImportDeclarationDraft
    documents: tuple[ActiveDocument, ...]
    commands: tuple[CommandOutcome, ...]
    findings: tuple[Finding, ...]
