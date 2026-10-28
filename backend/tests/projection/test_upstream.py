"""An upstream invoice (an earlier purchase in the chain) is not used for the draft."""

from decimal import Decimal

from builders import T0, doc, obs

from docuai.checks.catalogue import load_tolerances
from docuai.draft.commands import Command, SetDocumentType
from docuai.draft.model import DraftState
from docuai.draft.precedence import load_precedence
from docuai.projection.project import ProjectionInputs, project

MAKER = doc("maker", "commercial_invoice")  # manufacturer -> exporter
SELLER = doc("seller", "commercial_invoice")  # exporter -> importer
# Read by the invoice extractor: a type command keeps only its new type's extractor's facts.
INVOICE = "extract_invoice"
FACTS = (
    obs("maker", "header.exporter_name", "Basell International Trading FZE", extractor=INVOICE),
    obs(
        "maker",
        "header.importer_name",
        "PLASMAR PLASTIK VE KIMYA SAN. VE DIS. TIC. A.S",
        extractor=INVOICE,
    ),
    obs("maker", "header.invoice_total", "300.000,00", extractor=INVOICE),
    obs("maker", "row.description", "HOSTALEN CRP 100 BLACK", row_number=1, extractor=INVOICE),
    obs(
        "seller",
        "header.exporter_name",
        "PLASMAR PLASTİK VE KİMYA SANAYİ VE DIŞ TİCARET A.Ş.",
        extractor=INVOICE,
    ),
    obs("seller", "header.importer_name", "SAİPOL LTD", extractor=INVOICE),
    obs("seller", "header.invoice_total", "30.000,00", extractor=INVOICE),
    obs(
        "seller",
        "row.description",
        "PE - HDPE PIPE - HOSTALEN CRP100 BLACK",
        row_number=1,
        extractor=INVOICE,
    ),
)


def run(commands: tuple[Command, ...] = ()) -> DraftState:
    return project(
        ProjectionInputs(
            documents=(MAKER, SELLER),
            observations=FACTS,
            commands=commands,
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )


def test_the_invoice_to_the_exporter_is_upstream_and_not_used() -> None:
    state = run()
    assert [d.upstream_of for d in state.documents] == ["seller", None]
    assert state.draft.header["invoice_total"].value == Decimal("30000.00")
    assert len(state.draft.lines) == 1
    assert [f.params for f in state.findings if f.rule_id == "DOC-03"] == [{"kind": "purchase"}]


def test_a_user_who_sets_the_type_overrides_the_detection() -> None:
    command = SetDocumentType(
        command_id="c1", packet_id="pkt-1", actor="usr-1", created_at=T0,
        target="documents[maker].type", doc_type="commercial_invoice",
    )  # fmt: skip
    state = run((command,))
    assert all(d.upstream_of is None for d in state.documents)
    assert len(state.draft.lines) == 2
