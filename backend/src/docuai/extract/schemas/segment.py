"""What the model returns when splitting a file into documents (classification only)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class SegmentAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    first_page: int = Field(description="First page of the document, 1-based.")
    last_page: int = Field(description="Last page of the document, 1-based.")
    doc_type: str = Field(description="One of the listed document type ids.")
    certainty: Literal["high", "low"]


class SegmentationAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    documents: list[SegmentAnswer]
