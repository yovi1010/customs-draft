"""TARIC lookups as projection inputs (ARCHITECTURE.md §7: reference snapshots, no I/O).

The `reference` stage asks TARIC about each printed commodity code and hands the answers
to the projection as these immutable models; the projection decides what to do with them
(complete a code, raise HS-01/HS-02, estimate the duty).
"""

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class GoodsCode(_Frozen):
    code: str  # 10 digits
    description: str
    declarable: bool


type LookupStatus = Literal["valid", "completed", "ambiguous", "invalid", "not_found"]


class CodeLookup(_Frozen):
    """What TARIC says about one printed code on the declaration date.

    valid: the printed 10-digit code is declarable. completed: exactly one declarable
    code continues the printed one. ambiguous: several do (``candidates``). invalid: the
    printed 10-digit code exists but isn't declarable. not_found: TARIC doesn't know it.
    """

    printed: str  # digits only, as printed
    reference_date: str  # ISO date
    status: LookupStatus
    code: str | None = None  # the declarable code when valid or completed
    candidates: tuple[GoodsCode, ...] = ()


class Measure(_Frozen):
    measure_type: str  # e.g. 103 third country duty, 106 customs union, 142 tariff preference
    description: str
    duty_rate: str | None  # as TARIC writes it, e.g. "2.200 % " or "3.000 EUR"
    ad_valorem_percent: Decimal | None  # when duty_rate is a plain percentage
    additional_code: str | None


class MeasureSet(_Frozen):
    """TARIC's import measures for one declarable code from one origin on the declaration date."""

    code: str  # 10 digits
    origin: str  # ISO 3166 alpha-2
    reference_date: str  # ISO date
    measures: tuple[Measure, ...]


class SupplementaryUnit(_Frozen):
    """The supplementary unit TARIC requires for a declarable code (measure 109), if any."""

    code: str  # 10 digits
    reference_date: str  # ISO date
    unit: str | None  # TARIC measurement unit, e.g. NAR, NPR, LTR; None: none required
    source: str  # where it was read, e.g. "UK Trade Tariff (XI)"


class SupplementaryNeed(_Frozen):
    """A line whose code requires supplementary units (SUP-01 when the line has none)."""

    line_key: str
    unit: str  # TARIC measurement unit


class ConditionOption(_Frozen):
    """One way to meet a TARIC condition: every listed document together (a permutation)."""

    documents: tuple[str, ...]  # TARIC document codes (DE 12 03), e.g. ("N851",)
    unchecked: bool = False  # also has a condition no document shows, e.g. a quantity limit


class Certificate(_Frozen):
    code: str  # TARIC document code, e.g. N851, C644, Y929
    description: str


class DocumentCondition(_Frozen):
    """A TARIC measure condition that asks for documents: any one option meets it (§4.1)."""

    measure_type: str  # e.g. 410 veterinary control, 750 import control of organic products
    description: str  # the measure type's description
    options: tuple[ConditionOption, ...]
    otherwise: tuple[str, ...]  # TARIC action codes when no option is met, e.g. ("09",)
    certificates: tuple[Certificate, ...] = ()  # descriptions of the codes in the options


class ConditionSet(_Frozen):
    """The document conditions of the measures for one code from one origin on a date."""

    code: str  # 10 digits
    origin: str  # ISO 3166 alpha-2
    reference_date: str  # ISO date
    source: str  # where they were read, e.g. "UK Trade Tariff (XI)"
    conditions: tuple[DocumentCondition, ...]


class ItemDocument(_Frozen):
    """A packet document that meets a TARIC condition: its code goes onto the item (DE 12 03)."""

    code: str  # TARIC document code
    document_id: str
    doc_type: str
    number: str | None = None
    date: str | None = None


class DocumentRequirement(_Frozen):
    """A condition the goods can't be imported without, for one line (draft/conditions.py).

    ``met_by`` holds the packet documents of the option that meets it; empty means no
    option is met by a document in the packet (DOC-02). ``alternative`` says an option is
    the declarant's statement (e.g. a Y-code "goods not concerned") or a condition no
    document shows, so the documents may well not be needed.
    """

    line_key: str
    condition: DocumentCondition
    met_by: tuple[ItemDocument, ...] = ()
    alternative: bool = False
