"""Command and finding targets as typed paths (ARCHITECTURE.md §6.5).

header.gross_mass_kg
lines[<line_key>].commodity_code      lines[<line_key>]
documents[<document_id>].type         documents[<document_id>]
documents[<document_id>].consignee    (a document value that is no draft field)
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict

from docuai.draft.field_keys import DOCUMENT_KEYS, header_spec, line_spec

# A document's own attributes: its type, and its values that are no draft field.
DOCUMENT_ATTRIBUTES = frozenset({"type"} | {k.removeprefix("document.") for k in DOCUMENT_KEYS})


class HeaderPath(BaseModel):
    model_config = ConfigDict(frozen=True)
    scope: Literal["header"] = "header"
    field: str

    def __str__(self) -> str:
        return f"header.{self.field}"


class LinePath(BaseModel):
    model_config = ConfigDict(frozen=True)
    scope: Literal["line"] = "line"
    line_key: str
    field: str | None = None

    def __str__(self) -> str:
        suffix = f".{self.field}" if self.field else ""
        return f"lines[{self.line_key}]{suffix}"


class DocumentPath(BaseModel):
    model_config = ConfigDict(frozen=True)
    scope: Literal["document"] = "document"
    document_id: str
    attribute: str | None = None  # one of DOCUMENT_ATTRIBUTES

    def __str__(self) -> str:
        suffix = f".{self.attribute}" if self.attribute else ""
        return f"documents[{self.document_id}]{suffix}"


class PacketPath(BaseModel):
    """The packet as a whole, for packet-level findings such as the blockers (BLK-01..03)."""

    model_config = ConfigDict(frozen=True)
    scope: Literal["packet"] = "packet"

    def __str__(self) -> str:
        return "packet"


type TargetPath = HeaderPath | LinePath | DocumentPath | PacketPath


def parse_target(target: str) -> TargetPath:
    """Parse a target string; raises ValueError for unknown shapes or unregistered fields."""
    if target == "packet":
        return PacketPath()
    if target.startswith("header."):
        name = target.removeprefix("header.")
        if header_spec(name) is None:
            raise ValueError(f"unknown header field: {target}")
        return HeaderPath(field=name)
    for prefix in ("lines[", "documents["):
        if target.startswith(prefix):
            key, closing, rest = target.removeprefix(prefix).partition("]")
            if not key or not closing or (rest and not rest.startswith(".")):
                raise ValueError(f"malformed target: {target}")
            attribute = rest.removeprefix(".") or None
            if prefix == "lines[":
                if attribute is not None and line_spec(attribute) is None:
                    raise ValueError(f"unknown line field: {target}")
                return LinePath(line_key=key, field=attribute)
            if attribute is not None and attribute not in DOCUMENT_ATTRIBUTES:
                raise ValueError(f"unknown document attribute: {target}")
            return DocumentPath(document_id=key, attribute=attribute)
    raise ValueError(f"malformed target: {target}")
