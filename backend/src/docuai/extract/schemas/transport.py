"""What the model returns for a transport document (CMR, bill of lading, sea waybill).

Places come back as printed, with the country only when it is printed with them;
code maps them to a country (core/countries.py), never the model.
"""

from typing import Literal

from pydantic import Field

from docuai.extract.schemas.cited import Answer, Cited, CitedQuantity


class TransportHeader(Answer):
    taking_over_place: Cited | None = Field(
        description="Place where the carrier took over or received the goods, without the date."
    )
    taking_over_country: Cited | None = Field(
        description="Country printed for that place, when printed apart from the place name."
    )
    loading_place: Cited | None = Field(description="Port or place of loading, as printed.")
    loading_country: Cited | None = Field(
        description="Country printed for the place of loading, when printed apart from it."
    )
    gross_mass: CitedQuantity | None = Field(description="Total gross weight of the goods.")
    packages_count: Cited | None = Field(description="Total number of packages.")
    packages_kind: Cited | None = Field(description="Kind of package as printed, e.g. pallets.")
    shipper: Cited | None = Field(description="Sender's (shipper's) name, without the address.")
    consignee: Cited | None = Field(description="Consignee's name, without the address.")


class TransportExtraction(Answer):
    decimal_separator: Literal[",", "."] | None = Field(
        description="The decimal separator the document uses for weights, if you can tell."
    )
    header: TransportHeader
