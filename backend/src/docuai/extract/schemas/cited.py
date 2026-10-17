"""Printed values with citations, shared by every extraction schema.

Every value is the exact text printed on the document plus the short id of the line it
was read from. The model does no arithmetic, conversion or comparison (rule 5): units
come back as printed, numbers keep their own separators. Absent values are null.
"""

from pydantic import BaseModel, ConfigDict, Field


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Cited(Answer):
    value: str = Field(description="The value exactly as printed (verbatim substring).")
    line: str = Field(description="Short id of the line it is printed on, e.g. p1L12.")


class CitedQuantity(Answer):
    value: str = Field(description="The number exactly as printed, e.g. 1.226,00.")
    unit: str | None = Field(
        description="The unit exactly as printed next to it or in its column heading, e.g. kg, MT."
    )
    line: str
    unit_line: str | None = Field(
        description="Short id of the line the unit is printed on (the heading's line if there)."
    )


class CitedAmount(Answer):
    value: str = Field(
        description="The number exactly as printed, without any currency sign or code."
    )
    currency: str | None = Field(
        description="The currency sign or code printed next to the number (e.g. EUR, $), or null."
    )
    line: str


type Value = Cited | CitedQuantity | CitedAmount | None
