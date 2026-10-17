"""What the model returns for a packing list: printed values with citations (schemas/cited.py)."""

from typing import Literal

from pydantic import Field

from docuai.extract.schemas.cited import Answer, Cited, CitedQuantity


class PackingListHeader(Answer):
    gross_mass: CitedQuantity | None = Field(description="Total gross weight of the shipment.")
    net_mass: CitedQuantity | None = Field(description="Total net weight of the shipment.")
    packages_count: Cited | None = Field(description="Total number of packages.")
    packages_kind: Cited | None = Field(description="Kind of package as printed, e.g. pallets.")


class PackingListRow(Answer):
    lines: list[str] = Field(description="Short ids of every line this goods row spans.")
    description: Cited
    article_no: Cited | None
    quantity: CitedQuantity | None = Field(description="Quantity of goods and its unit.")
    net_mass: CitedQuantity | None
    gross_mass: CitedQuantity | None
    packages_count: Cited | None = Field(description="Number of packages for this row.")


class PackingListExtraction(Answer):
    decimal_separator: Literal[",", "."] | None = Field(
        description="The decimal separator the document uses for weights, if you can tell."
    )
    header: PackingListHeader
    rows: list[PackingListRow] = Field(description="Every goods row, in document order.")
