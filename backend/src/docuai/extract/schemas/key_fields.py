"""What the model returns for a tier-2 document (ARCHITECTURE.md §4.1): key fields only."""

from typing import Literal

from pydantic import Field

from docuai.extract.schemas.cited import Answer, Cited, CitedAmount, CitedQuantity


class KeyFieldsGoods(Answer):
    lines: list[str] = Field(description="Short ids of every line this goods entry spans.")
    description: Cited
    origin: Cited | None = Field(description="Country of origin printed for these goods.")
    commodity_code: Cited | None = Field(
        description="HS, CN or TARIC code printed for these goods, as printed."
    )


class KeyFieldsExtraction(Answer):
    decimal_separator: Literal[",", "."] | None = Field(
        description="The decimal separator the document uses, if you can tell."
    )
    document_number: Cited | None = Field(
        description="This document's own number or reference (certificate no., MRN, invoice no.)."
    )
    document_date: Cited | None = Field(description="The date this document was issued.")
    issuer: Cited | None = Field(
        description="Who issued, certified or signed it: authority, chamber or company."
    )
    origin: Cited | None = Field(
        description="Country of origin stated for all goods (not the exporting country)."
    )
    invoices: list[Cited] = Field(
        description="Numbers of the commercial invoices this document refers to."
    )
    amount: CitedAmount | None = Field(
        description="Total amount this document charges (freight, insurance or other service)."
    )
    gross_mass: CitedQuantity | None = Field(description="Total gross weight of the goods.")
    packages_count: Cited | None = Field(description="Total number of packages.")
    goods: list[KeyFieldsGoods] = Field(
        description="Goods this document lists with their own origin, in document order."
    )
