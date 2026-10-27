"""Observations: immutable, content-addressed facts read from documents.

Ported from customs_automation core/observations.py; see docs/porting.md for
what changed. Nothing downstream modifies an observation. Re-extraction writes
new observations next to the old ones (ARCHITECTURE.md §3, rule 1).
"""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from docuai.core.ids import stable_sha256

_SHA256 = r"^[0-9a-f]{64}$"


class _Immutable(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ObservationSource(_Immutable):
    """Where an observed value is printed: file, page, cited layout lines and geometry."""

    file_id: str
    file_sha256: str = Field(pattern=_SHA256)
    document_id: str
    page_id: str
    page_number: int = Field(ge=1)
    line_ids: tuple[str, ...] = ()
    table_id: str | None = None
    cell_id: str | None = None
    token_ids: tuple[str, ...] = ()
    character_span: tuple[int, int]
    source_text_length: int = Field(ge=0)
    polygon: tuple[tuple[float, float], ...] | None = None

    @model_validator(mode="after")
    def _check_bounds(self) -> Self:
        start, end = self.character_span
        if start < 0 or end <= start or end > self.source_text_length:
            raise ValueError("character_span must be ordered and within source_text_length")
        if self.polygon is not None and (
            len(self.polygon) < 3
            or any(not 0.0 <= coordinate <= 1.0 for point in self.polygon for coordinate in point)
        ):
            raise ValueError("polygon must have at least three points normalised to 0-1")
        return self


class ObservationDerivation(_Immutable):
    """Lineage of an observation computed from other observations."""

    parent_observation_ids: tuple[str, ...] = Field(min_length=1)
    operation: str
    version: str
    parameters_sha256: str | None = Field(default=None, pattern=_SHA256)


class Observation(_Immutable):
    """One value read from one place, by one extractor version."""

    schema_version: str = "document_observation.v2"
    observation_id: str
    content_sha256: str = Field(pattern=_SHA256)
    source: ObservationSource
    field_key: str
    row_id: str | None = None
    raw_value: str
    normalized_value: str | None = None
    confidence: Decimal = Field(ge=0, le=1)
    # False when the cited line does not print the value (extract/citations.py): the
    # value is kept, with low confidence, and CIT-01 asks for a look.
    verified: bool = True
    # True when the printed number reads two ways ("22.000": 22 or 22 000) and none of the
    # document's numbers of its kind settle which (extract/builder.py): it is read with the
    # document's separator, with low confidence, and NUM-01 asks for a look.
    ambiguous_number: bool = False
    extractor: str
    extractor_version: str
    config_sha256: str = Field(pattern=_SHA256)
    created_at: datetime
    derivation: ObservationDerivation | None = None

    @classmethod
    def create(
        cls,
        *,
        source: ObservationSource,
        field_key: str,
        raw_value: str,
        normalized_value: str | None,
        confidence: Decimal,
        extractor: str,
        extractor_version: str,
        config_sha256: str,
        row_id: str | None = None,
        created_at: datetime | None = None,
        derivation: ObservationDerivation | None = None,
        verified: bool = True,
        ambiguous_number: bool = False,
    ) -> Self:
        """Build an observation whose id is derived from source, value and extractor.

        ``created_at``, ``confidence``, ``verified`` and ``ambiguous_number`` are not part of
        the identity: the same value read from the same place by the same extractor is the
        same fact.
        """
        identity = stable_sha256(
            {
                "schema_version": "document_observation.v2",
                "source": source.model_dump(mode="json"),
                "field_key": field_key,
                "row_id": row_id,
                "raw_value": raw_value,
                "normalized_value": normalized_value,
                "extractor": extractor,
                "extractor_version": extractor_version,
                "config_sha256": config_sha256,
                "derivation": derivation.model_dump(mode="json") if derivation else None,
            }
        )
        return cls(
            observation_id=f"obs-{identity[:24]}",
            content_sha256=identity,
            source=source,
            field_key=field_key,
            row_id=row_id,
            raw_value=raw_value,
            normalized_value=normalized_value,
            confidence=confidence,
            extractor=extractor,
            extractor_version=extractor_version,
            config_sha256=config_sha256,
            created_at=created_at or datetime.now(UTC),
            derivation=derivation,
            verified=verified,
            ambiguous_number=ambiguous_number,
        )


class ExtractionSourceRowIdentity(_Immutable):
    """Source coordinates of one document row. Never text or values (ARCHITECTURE.md §6.2)."""

    document_id: str = Field(min_length=1)
    segment_id: str | None = None
    page_id: str | None = None
    page_number: int | None = Field(default=None, ge=1)
    table_id: str | None = None
    row_number: int | None = Field(default=None, ge=1)
    line_number: int | None = Field(default=None, ge=1)
    cell_ids: tuple[str, ...] = ()
    token_ids: tuple[str, ...] = ()
    character_span: tuple[int, int] | None = None

    @model_validator(mode="after")
    def _check_anchor(self) -> Self:
        if (
            self.row_number is None
            and self.line_number is None
            and not self.cell_ids
            and not self.token_ids
            and self.character_span is None
        ):
            raise ValueError("source row identity requires a stable row position")
        if self.character_span is not None:
            start, end = self.character_span
            if start < 0 or end <= start:
                raise ValueError("character_span must be ordered and non-negative")
        return self


def build_extraction_source_row_id(identity: ExtractionSourceRowIdentity) -> str:
    """Stable row id (the goods line's ``line_key``), from source coordinates only."""
    return f"source-row-{_source_row_digest(identity)[:24]}"


def _source_row_digest(identity: ExtractionSourceRowIdentity) -> str:
    return stable_sha256(
        {
            "schema_version": "extraction_source_row.v1",
            "source_row": identity.model_dump(mode="json"),
        }
    )
