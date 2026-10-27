"""The document type registry, loaded from document_types.yaml (data, not code)."""

from collections.abc import Mapping
from functools import lru_cache
from importlib.resources import files
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict


class DocumentType(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    tier: Literal[1, 2, 3]
    extractor: str | None
    description: str
    invoice_like: bool = False  # counts for the "no invoice-like document" blocker (BLK-01)


class DocumentTypes(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: int
    types: Mapping[str, DocumentType]

    def known(self, doc_type: str) -> bool:
        return doc_type in self.types

    def invoice_like(self, doc_type: str) -> bool:
        found = self.types.get(doc_type)
        return found.invoice_like if found else False

    def extractor(self, doc_type: str) -> str | None:
        found = self.types.get(doc_type)
        return found.extractor if found else None

    def reads_with(self, doc_type: str, extractor: str) -> bool:
        """Whether ``extractor`` (an observation's, without version) reads this type."""
        name = self.extractor(doc_type)
        return name is not None and name.partition(".")[0] == extractor


@lru_cache(maxsize=1)
def load_document_types() -> DocumentTypes:
    text = files(__package__).joinpath("document_types.yaml").read_text(encoding="utf-8")
    return DocumentTypes.model_validate(yaml.safe_load(text))
