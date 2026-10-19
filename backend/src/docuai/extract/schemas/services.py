"""What the model returns for a service invoice (freight, forwarding, port, storage ...).

Each service line as printed: what it is, its amount, and where it applies. The model also
names the kind of service from a fixed list and the country each place is in: perception.
Code decides what that means for the customs value and the VAT base (draft/services.py).
Kept small: Anthropic's structured-output grammar limits the number of nullable fields.
"""

from typing import Literal

from pydantic import Field

from docuai.extract.schemas.cited import Answer, Cited, CitedAmount

type ServiceKind = Literal[
    "transport", "insurance", "handling", "storage", "inspection", "documentation",
    "forwarding", "customs_clearance", "duties_taxes", "other",
]  # fmt: skip


class ServiceLine(Answer):
    lines: list[str] = Field(description="Short ids of every line this service line spans.")
    description: Cited = Field(description="What the service is, as printed.")
    kind: ServiceKind = Field(
        description="transport: carrying the goods (freight, haulage, on-carriage, trucking,"
        " or a forwarding charge billed for a route); insurance: cargo insurance;"
        " handling: loading, unloading, terminal or port handling; storage: storage,"
        " warehousing, demurrage, detention; inspection: inspection, survey, container"
        " cleaning, sampling; documentation: delivery order, bill of lading or other"
        " document fees; forwarding: a forwarder's or agent's fee without a route;"
        " customs_clearance: customs declaration or brokerage fees; duties_taxes: duties,"
        " VAT or other taxes paid on the buyer's behalf; other: anything else."
    )
    amount: CitedAmount | None = Field(
        description="The line's amount before VAT, in the currency of the invoice total."
    )
    from_place: Cited | None = Field(description="For transport: where it starts, as printed.")
    to_place: Cited | None = Field(
        description="For transport: where it ends; for any other service: where it is done."
    )
    from_country: str = Field(
        description="ISO 3166 alpha-2 code of the country from_place is in, or empty."
    )
    to_country: str = Field(
        description="ISO 3166 alpha-2 code of the country to_place is in, or empty."
    )


class ServicesExtraction(Answer):
    decimal_separator: Literal[",", "."] | None = Field(
        description="The decimal separator the document uses for amounts, if you can tell."
    )
    document_number: Cited | None = Field(description="This invoice's own number.")
    document_date: Cited | None = Field(description="The date this invoice was issued.")
    issuer: Cited | None = Field(description="The company that issued the invoice.")
    total_amount: CitedAmount | None = Field(
        description="Total of the services before VAT, with its currency."
    )
    vat_rate: Cited | None = Field(
        description="The VAT rate charged on the services, the number only (e.g. 0, 20)."
    )
    services: list[ServiceLine] = Field(description="Every service line, in document order.")
