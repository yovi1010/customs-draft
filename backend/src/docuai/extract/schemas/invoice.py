"""What the model returns for an invoice: printed values with citations, nothing computed.

Every value is the exact text printed on the document plus the short id of the line it
was read from. The model does no arithmetic, conversion or comparison (rule 5): units
come back as printed, numbers keep their own separators. Absent values are null.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _Answer(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Cited(_Answer):
    value: str = Field(description="The value exactly as printed (verbatim substring).")
    line: str = Field(description="Short id of the line it is printed on, e.g. p1L12.")


class CitedQuantity(_Answer):
    value: str = Field(description="The number exactly as printed, e.g. 1.226,00.")
    unit: str | None = Field(
        description="The unit exactly as printed next to it or in its column heading, e.g. kg, MT."
    )
    line: str
    unit_line: str | None = Field(
        description="Short id of the line the unit is printed on (the heading's line if there)."
    )


class CitedAmount(_Answer):
    value: str = Field(
        description="The number exactly as printed, without any currency sign or code."
    )
    currency: str | None = Field(
        description="The currency sign or code printed next to the number (e.g. EUR, $), or null."
    )
    line: str


class InvoiceHeader(_Answer):
    invoice_number: Cited | None
    invoice_date: Cited | None
    currency: Cited | None
    total_amount: CitedAmount | None = Field(description="Total amount payable for the goods.")
    incoterm: Cited | None = Field(description="Three-letter Incoterm only, e.g. FCA.")
    incoterm_place: Cited | None
    gross_mass: CitedQuantity | None = Field(description="Total gross weight of the shipment.")
    net_mass: CitedQuantity | None = Field(description="Total net weight of the shipment.")
    packages_count: Cited | None = Field(description="Total number of packages.")
    packages_kind: Cited | None = Field(description="Kind of package as printed, e.g. pallets.")
    country_of_origin: Cited | None = Field(description="Origin stated for all goods, if any.")
    seller_name: Cited | None
    buyer_name: Cited | None


class InvoiceRow(_Answer):
    lines: list[str] = Field(description="Short ids of every line this goods row spans.")
    description: Cited
    article_no: Cited | None
    quantity: CitedQuantity | None = Field(description="Invoiced quantity and its unit.")
    amount: CitedAmount | None = Field(description="Row total amount (not the unit price).")
    net_mass: CitedQuantity | None
    gross_mass: CitedQuantity | None
    commodity_code: Cited | None = Field(description="HS/CN code printed for this row, if any.")
    origin: Cited | None
    packages_count: Cited | None


class InvoiceAdjustment(_Answer):
    label: Cited = Field(description="What the adjustment is, as printed, e.g. Credit Note.")
    kind: Literal["deduction", "charge"] = Field(
        description="deduction: lowers the price of these goods (discount, rebate, credit"
        " note); charge: added to the goods (freight, insurance, packing, other costs)."
    )
    amount: CitedAmount


class InvoiceExtraction(_Answer):
    decimal_separator: Literal[",", "."] | None = Field(
        description="The decimal separator the document uses for amounts, if you can tell."
    )
    header: InvoiceHeader
    rows: list[InvoiceRow] = Field(description="Every goods row, in document order.")
    adjustments: list[InvoiceAdjustment] = Field(
        description="Amounts printed outside the goods rows that lead from them to the total."
    )
