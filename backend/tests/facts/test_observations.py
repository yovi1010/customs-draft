from datetime import UTC, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from docuai.facts.observations import (
    ExtractionSourceRowIdentity,
    Observation,
    ObservationSource,
    build_extraction_candidate_id,
    build_extraction_observation_id,
    build_extraction_source_row_id,
)

SHA = "a" * 64


def source(**overrides: object) -> ObservationSource:
    fields: dict[str, object] = {
        "file_id": "file-1",
        "file_sha256": SHA,
        "document_id": f"{SHA}:1-1",
        "page_id": f"{SHA}:1",
        "page_number": 1,
        "line_ids": ("L12",),
        "character_span": (20, 28),
        "source_text_length": 40,
        "polygon": ((0.1, 0.1), (0.3, 0.1), (0.3, 0.12)),
    }
    fields.update(overrides)
    return ObservationSource.model_validate(fields)


def observe(value: str, **overrides: object) -> Observation:
    return Observation.create(
        source=source(),
        field_key="packing.gross_mass",
        raw_value=value,
        normalized_value=value,
        confidence=Decimal("0.9"),
        extractor="extract_packing_list",
        extractor_version="v1",
        config_sha256=SHA,
        **overrides,  # type: ignore[arg-type]
    )


def test_identity_is_content_addressed() -> None:
    first = observe("1226", created_at=datetime(2026, 1, 1, tzinfo=UTC))
    again = observe("1226", created_at=datetime(2026, 2, 1, tzinfo=UTC))
    other = observe("1262")
    assert first.observation_id == again.observation_id
    assert first.observation_id != other.observation_id
    assert first.observation_id.startswith("obs-")


def test_row_id_is_part_of_identity() -> None:
    assert observe("1", row_id="r1").observation_id != observe("1", row_id="r2").observation_id


def test_observations_are_frozen() -> None:
    observation = observe("1226")
    with pytest.raises(ValidationError):
        observation.raw_value = "999"  # type: ignore[misc]


@pytest.mark.parametrize(
    "overrides",
    [
        {"character_span": (10, 5)},
        {"character_span": (0, 41)},
        {"polygon": ((0.1, 0.1), (0.2, 0.2))},
        {"polygon": ((0.1, 0.1), (1.2, 0.1), (0.3, 0.3))},
    ],
)
def test_source_rejects_bad_geometry(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        source(**overrides)


def test_row_ids_come_from_coordinates_only() -> None:
    row = ExtractionSourceRowIdentity(
        document_id="doc-1", page_number=2, table_id="t1", row_number=3
    )
    same = ExtractionSourceRowIdentity(
        document_id="doc-1", page_number=2, table_id="t1", row_number=3
    )
    next_row = row.model_copy(update={"row_number": 4})
    assert build_extraction_source_row_id(row) == build_extraction_source_row_id(same)
    assert build_extraction_source_row_id(row) != build_extraction_source_row_id(next_row)
    assert build_extraction_source_row_id(row).startswith("source-row-")
    assert build_extraction_observation_id(row).startswith("obs-")
    assert build_extraction_candidate_id(row, candidate_kind="hs") != build_extraction_candidate_id(
        row, candidate_kind="origin"
    )


def test_row_identity_requires_an_anchor() -> None:
    with pytest.raises(ValidationError, match="stable row position"):
        ExtractionSourceRowIdentity(document_id="doc-1", page_number=1)
