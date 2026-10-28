"""What the model returns about each page when a file is split into documents.

Perception only (rule 5): what the page shows. Which pages form one document is decided
in code from these cues (`extract/boundaries.py`, weights in `segment_rules.yaml`).
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class PagePerception(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    page: int = Field(description="The page number from the [page N] marker.")
    doc_type: str = Field(
        description="One of the listed document type ids: the document this page is part of."
    )
    certainty: Literal["high", "low"]
    heading: bool = Field(
        description="The page starts a document: letterhead, document title or form header "
        "at its top. A section title inside a document is not one."
    )
    page_number: int | None = Field(
        description="This document's printed page number on this page ('Page 2 of 3' -> 2)."
    )
    page_total: int | None = Field(
        description="This document's printed page count on this page ('Page 2 of 3' -> 3)."
    )
    references: list[str] = Field(
        description="This document's own numbers printed on this page (invoice no., B/L no., "
        "MRN, certificate no.), as printed; not numbers of other documents it refers to."
    )
    issuer: str | None = Field(description="Who issued the document, as printed on this page.")
    continued: bool = Field(
        description="The page prints a cue that it continues an earlier page: 'continued', "
        "'carried forward', a running total brought over, a table without its header."
    )


class SegmentationAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    pages: list[PagePerception]
