"""The M2 rules on hand-written facts: PKG-01/02, MASS-01/03, VAL-02, DOC-01, ORG-01, PTY-01."""

from builders import doc, obs

from docuai.checks.catalogue import load_tolerances
from docuai.draft.documents import DocumentInfo
from docuai.draft.precedence import load_precedence
from docuai.facts.observations import Observation
from docuai.projection.project import ProjectionInputs, project

INV, PL, PL2 = (
    doc("inv", "commercial_invoice"),
    doc("pl", "packing_list"),
    doc("pl2", "packing_list"),
)
CMR, COO = doc("cmr", "cmr"), doc("coo", "certificate_of_origin")
LINE = (
    obs("inv", "row.description", "PVC granules", row_number=1),
    obs("inv", "row.net_mass_kg", "22500", row_number=1, normalized="22500"),
)


def rules(observations: tuple[Observation, ...], documents: tuple[DocumentInfo, ...]) -> set[str]:
    state = project(
        ProjectionInputs(
            documents=documents,
            observations=observations,
            commands=(),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )
    return {f.rule_id for f in state.findings}


def gross(document_id: str, kg: str) -> Observation:
    return obs(document_id, "header.gross_mass_kg", kg, normalized=kg)


def test_mass_01_compares_document_types_within_two_percent() -> None:
    assert "MASS-01" in rules((*LINE, gross("pl", "22840"), gross("cmr", "24000")), (INV, PL, CMR))
    assert "MASS-01" not in rules(
        (*LINE, gross("pl", "22840"), gross("cmr", "23000")), (INV, PL, CMR)
    )


def test_mass_01_adds_up_partial_documents_first() -> None:
    facts = (*LINE, gross("pl", "11420"), gross("pl2", "11420"), gross("cmr", "22840"))
    assert "MASS-01" not in rules(facts, (INV, PL, PL2, CMR))


def test_pkg_01_compares_counts_of_the_same_kind_only() -> None:
    def packages(document_id: str, count: str, kind: str) -> tuple[Observation, ...]:
        return (
            obs(document_id, "header.packages_count", count),
            obs(document_id, "header.packages_kind", kind),
        )

    pallets_and_bags = (*LINE, *packages("pl", "1012", "bags"), *packages("cmr", "8", "pallets"))
    assert "PKG-01" not in rules(pallets_and_bags, (INV, PL, CMR))
    differing = (*LINE, *packages("pl", "18", "pallets"), *packages("cmr", "20", "pallets"))
    assert "PKG-01" in rules(differing, (INV, PL, CMR))


def test_doc_01_needs_a_transport_document() -> None:
    assert "DOC-01" in rules(LINE, (INV, PL))
    assert "DOC-01" not in rules(LINE, (INV, CMR))


def test_org_01_when_the_proof_disagrees_with_the_invoice() -> None:
    invoice_origin = obs("inv", "row.origin", "Belgium", row_number=1)
    assert "ORG-01" in rules(
        (*LINE, invoice_origin, obs("coo", "document.origin", "Germany")), (INV, COO)
    )
    assert "ORG-01" not in rules(
        (*LINE, invoice_origin, obs("coo", "document.origin", "BE")), (INV, COO)
    )


def test_pty_01_accepts_a_valid_eori_only() -> None:
    found = rules((*LINE, obs("inv", "header.importer_eori", "BG126705405")), (INV, CMR))
    assert "PTY-01" in found  # the declarant's EORI is still missing
    state = project(
        ProjectionInputs(
            documents=(INV, CMR),
            observations=(*LINE, obs("inv", "header.importer_eori", "BG126705405")),
            commands=(),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )
    targets = [f.targets[0] for f in state.findings if f.rule_id == "PTY-01"]
    assert targets == ["header.declarant_eori"]


def test_mass_03_and_pkg_02() -> None:
    line_gross = obs("inv", "row.gross_mass_kg", "22840", row_number=1, normalized="22840")
    found = rules((*LINE, line_gross, gross("pl", "23000")), (INV, PL, CMR))
    assert {"MASS-03", "PKG-02"} <= found


def test_inc_01_until_a_freight_amount_is_in_the_packet() -> None:
    freight = doc("fr", "freight_invoice")
    fca = (*LINE, obs("inv", "header.incoterm", "FCA"))
    assert "INC-01" in rules(fca, (INV, CMR))
    with_amount = (
        *fca,
        obs("fr", "document.amount", "1.250,00"),
        obs("fr", "document.currency", "EUR"),
    )
    assert "INC-01" not in rules(with_amount, (INV, CMR, freight))
    assert "INC-01" not in rules((*LINE, obs("inv", "header.incoterm", "CIF")), (INV, CMR))


def test_line_01_for_unmatched_lines_and_rows() -> None:
    packing = (
        obs("pl", "row.description", "PVC granules 25 kg bags", row_number=1),
        obs("pl", "row.description", "ON 17 PALLETS", row_number=2),
    )
    state = project(
        ProjectionInputs(
            documents=(INV, PL, CMR),
            observations=(*LINE, *packing),
            commands=(),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )
    found = [f for f in state.findings if f.rule_id == "LINE-01"]
    assert [f.params["side"] for f in found] == ["rows"]  # the line matched; the pallets row didn't
    assert found[0].params["rows"] == "ON 17 PALLETS"
    assert "LINE-01" in rules(LINE, (INV, PL, CMR))  # a packing list with no rows at all
