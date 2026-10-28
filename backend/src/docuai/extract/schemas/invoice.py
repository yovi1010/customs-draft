"""What the model returns for an invoice: printed values with citations (schemas/cited.py).

This schema is over Anthropic's structured-output grammar limit ("The compiled grammar is
too large", since ``origin_statement`` on 2026-10-20). The Anthropic adapter therefore
sends the schema in the prompt instead of as a grammar and the client validates the
answer (llm/anthropic.py), so the schema's size doesn't limit which provider extracts.
"""

from typing import Literal

from pydantic import Field

from docuai.extract.schemas.cited import Answer, Cited, CitedAmount, CitedQuantity


class InvoiceHeader(Answer):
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
    origin_statement: Cited | None = Field(
        description="First line of the exporter's statement on preferential origin, if any."
    )


class InvoiceRow(Answer):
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


class InvoiceAdjustment(Answer):
    label: Cited = Field(description="What the adjustment is, as printed, e.g. Credit Note.")
    kind: Literal["deduction", "charge"] = Field(
        description="deduction: lowers the price of these goods (discount, rebate, credit"
        " note); charge: added to the goods (freight, insurance, packing, other costs)."
    )
    amount: CitedAmount


class InvoiceExtraction(Answer):
    decimal_separator: Literal[",", "."] | None = Field(
        description="The decimal separator the document uses for amounts, if you can tell."
    )
    header: InvoiceHeader
    rows: list[InvoiceRow] = Field(description="Every goods row, in document order.")
    adjustments: list[InvoiceAdjustment] = Field(
        description="Amounts printed outside the goods rows that lead from them to the total."
    )
