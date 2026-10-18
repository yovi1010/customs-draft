"""The M3 exit check on the corpus: does the packet's draft give a complete, valid BG415A?

The company's MISV details are not packet data, so a fixed test profile fills them; what
is left are the packet's own gaps (missing or malformed values) and XSD errors.
"""

from datetime import UTC, datetime

from docuai.draft.model import DraftState
from docuai.export.bg415a.validator import validation_errors
from docuai.export.bg415a.writer import write_bg415a
from docuai.export.declaration import ExportRequest, build_declaration, default_profile

TEST_COMPANY = default_profile().model_copy(
    update={
        "sender": "DocuAI corpus", "sender_code": "BG999999999", "recipient": "BG Customs",
        "recipient_code": "BGCUST", "lodging_office": "BG005800", "declarant_eori": "BG999999999",
    }
)  # fmt: skip
REQUEST = ExportRequest(lrn="CORPUS", prepared_at=datetime(2026, 1, 1, tzinfo=UTC))


def xml_problems(state: DraftState) -> list[str]:
    """Empty when the XML is complete and valid; else "<element> <reason>: <target>" lines."""
    declaration, gaps = build_declaration(state, TEST_COMPANY, REQUEST)
    if declaration is None:
        return [f"{g.element} {g.reason}: {g.target}" for g in gaps]
    return [f"xsd: {error}" for error in validation_errors(write_bg415a(declaration))]
