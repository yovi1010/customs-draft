"""The YAML spec of a synthetic packet (docs/test-packets.md): the shipment's ground truth.

One spec describes the shipment once (parties, terms, goods lines) and the documents to
render from it. A document may override what it prints (``overrides``) to plant a
deliberate inconsistency; the expected draft still follows the documents by precedence,
and the spec lists the findings that must and must not appear.
"""

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

type DocType = Literal[
    "commercial_invoice", "packing_list", "cmr", "certificate_of_origin", "freight_invoice",
    "atr",
]  # fmt: skip
type Language = Literal["en", "de", "tr"]


class _Spec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Party(_Spec):
    name: str
    address: str
    country: str  # country name as printed, e.g. "Turkey"


class Line(_Spec):
    description: str
    article: str | None = None
    quantity: Decimal
    unit: str  # as printed: PCS, KG, MT …
    amount: Decimal  # row total in the invoice currency
    net_kg: Decimal
    gross_kg: Decimal
    packages: int
    origin: str  # country name as printed on the invoice


class Overrides(_Spec):
    """What one document prints differently from the shipment (a planted inconsistency)."""

    gross_kg: Decimal | None = None
    packages: int | None = None
    package_kind: str | None = None  # e.g. a CMR counting pallets of bags
    origin: str | None = None  # on a certificate of origin
    total: Decimal | None = None  # on an invoice


class Document(_Spec):
    type: DocType
    file: str  # file name inside files/; documents with the same file are merged in one PDF
    language: Language = "en"
    scan: bool = False  # rendered as a degraded image (goes through OCR)
    amount: Decimal | None = None  # a freight invoice's amount
    overrides: Overrides = Overrides()


class Findings(_Spec):
    must: tuple[str, ...] = ()
    must_not: tuple[str, ...] = ()


class PacketSpec(_Spec):
    packet: str = Field(pattern=r"^syn(-[a-z0-9]+)+$")
    purpose: str  # what this packet tests, one sentence
    declaration_date: str
    seller: Party
    buyer: Party
    invoice_number: str
    invoice_date: str
    currency: str  # ISO code, printed as is
    incoterm: str
    incoterm_place: str
    decimal: Literal[",", "."] = "."  # the documents' number format
    package_kind: str  # as printed, e.g. pallets, bags
    package_code: str  # its CL017 code, for the expected draft
    unit_code: str  # UN/ECE code of the invoice unit, for the expected draft
    dispatch_country: str  # ISO code of the CMR's place of taking over
    lines: tuple[Line, ...] = Field(min_length=1)
    credit: Decimal | None = None  # a credit note deducted on the invoice
    documents: tuple[Document, ...] = Field(min_length=1)
    findings: Findings = Findings()
