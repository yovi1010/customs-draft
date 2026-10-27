"""Builders for hand-written facts in projection tests."""

from datetime import UTC, datetime
from decimal import Decimal

from docuai.core.numbers import DecimalSeparator
from docuai.draft.commands import ChooseCandidate, ClearValue, SetValue
from docuai.draft.documents import DocumentInfo
from docuai.facts.observations import (
    ExtractionSourceRowIdentity,
    Observation,
    ObservationSource,
    build_extraction_source_row_id,
)

SHA = "a" * 64
T0 = datetime(2026, 10, 15, 9, 0, tzinfo=UTC)


def doc(document_id: str, doc_type: str, separator: DecimalSeparator | None = ",") -> DocumentInfo:
    return DocumentInfo(document_id=document_id, doc_type=doc_type, decimal_separator=separator)


def row(document_id: str, number: int) -> str:
    return build_extraction_source_row_id(
        ExtractionSourceRowIdentity(document_id=document_id, table_id="t1", row_number=number)
    )


def obs(
    document_id: str,
    field_key: str,
    raw: str,
    *,
    row_number: int | None = None,
    normalized: str | None = None,
    confidence: str = "0.95",
    page: int = 1,
    extractor_version: str = "v1",
    extractor: str = "test",
    line_ids: tuple[str, ...] = ("L1",),
) -> Observation:
    return Observation.create(
        source=ObservationSource(
            file_id=f"file-{document_id}",
            file_sha256=SHA,
            document_id=document_id,
            page_id=f"{document_id}:p{page}",
            page_number=page,
            line_ids=line_ids,
            character_span=(0, max(len(raw), 1)),
            source_text_length=max(len(raw), 1),
        ),
        field_key=field_key,
        row_id=row(document_id, row_number) if row_number is not None else None,
        raw_value=raw,
        normalized_value=normalized,
        confidence=Decimal(confidence),
        extractor=extractor,
        extractor_version=extractor_version,
        config_sha256=SHA,
        created_at=T0,
    )


def set_value(cid: str, target: str, value: str, before: str | None) -> SetValue:
    return SetValue(
        command_id=cid, packet_id="pkt-1", actor="usr-1", created_at=T0, target=target,
        value=value, before=before,
    )  # fmt: skip


def choose(cid: str, target: str, observation_id: str, before: str | None) -> ChooseCandidate:
    return ChooseCandidate(
        command_id=cid, packet_id="pkt-1", actor="usr-1", created_at=T0, target=target,
        observation_id=observation_id, before=before,
    )  # fmt: skip


def clear(cid: str, target: str, before: str | None) -> ClearValue:
    return ClearValue(
        command_id=cid, packet_id="pkt-1", actor="usr-1", created_at=T0, target=target,
        before=before,
    )  # fmt: skip
