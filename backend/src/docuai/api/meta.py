"""Reference metadata the UI needs to render the draft: the field registry and document types."""

from fastapi import APIRouter
from pydantic import BaseModel

from docuai.draft.document_types import load_document_types
from docuai.draft.field_keys import HEADER_FIELDS, LINE_FIELDS, FieldSpec

router = APIRouter(prefix="/api/meta", tags=["meta"])


class DocumentTypeMeta(BaseModel):
    doc_type: str
    tier: int


class Meta(BaseModel):
    header_fields: list[FieldSpec]
    line_fields: list[FieldSpec]
    document_types: list[DocumentTypeMeta]


@router.get("")
async def get_meta() -> Meta:
    types = load_document_types()
    return Meta(
        header_fields=list(HEADER_FIELDS),
        line_fields=list(LINE_FIELDS),
        document_types=[
            DocumentTypeMeta(doc_type=name, tier=spec.tier) for name, spec in types.types.items()
        ],
    )
