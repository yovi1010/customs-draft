"""MASS-05 and PKG-03: transport-document numbers that are implausible on their face.

The cases come from the CMR evaluation (docs/decisions/cmr-eval-2026-10.md): a package
count of 1 920 001, a gross mass that is an HS code (89429090), a count equal to the mass.
"""

from builders import doc, obs

from docuai.checks.catalogue import load_tolerances
from docuai.draft.documents import DocumentInfo
from docuai.draft.findings import Finding, Severity
from docuai.draft.precedence import load_precedence
from docuai.facts.observations import Observation
from docuai.projection.project import ProjectionInputs, project

CMR, BL, INV = doc("cmr", "cmr"), doc("bl", "bill_of_lading"), doc("inv", "commercial_invoice")


def findings(
    observations: tuple[Observation, ...], documents: tuple[DocumentInfo, ...]
) -> dict[str, Finding]:
    state = project(
        ProjectionInputs(
            documents=documents,
            observations=observations,
            commands=(),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )
    return {f.rule_id: f for f in state.findings}


def gross(document_id: str, kg: str) -> Observation:
    return obs(document_id, "header.gross_mass_kg", kg, normalized=kg)


def packages(document_id: str, count: str) -> Observation:
    return obs(document_id, "header.packages_count", count, normalized=count)


def test_ordinary_truck_load_raises_nothing() -> None:
    found = findings((gross("cmr", "22334"), packages("cmr", "18")), (CMR,))
    assert "MASS-05" not in found
    assert "PKG-03" not in found


def test_mass_05_gross_mass_above_what_a_truck_carries() -> None:
    found = findings((gross("cmr", "100000"), packages("cmr", "98")), (CMR,))
    assert found["MASS-05"].severity is Severity.CHECK
    assert found["MASS-05"].targets == ("header.gross_mass_kg",)
    assert found["MASS-05"].params["reason"] == "limit"
    assert "MASS-05" not in findings((gross("cmr", "24000"),), (CMR,))


def test_mass_05_has_no_limit_for_a_sea_document() -> None:
    assert "MASS-05" not in findings((gross("bl", "2500000"),), (BL,))


def test_mass_05_gross_mass_shaped_like_a_commodity_code() -> None:
    found = findings((gross("bl", "89429090"),), (BL,))
    assert found["MASS-05"].params["reason"] == "code"
    assert "MASS-05" not in findings((gross("bl", "89429090.5"),), (BL,))  # not a whole number
    assert "MASS-05" not in findings((gross("bl", "1234567"),), (BL,))  # 7 digits


def test_mass_05_gross_mass_equal_to_a_line_commodity_code() -> None:
    line = (
        obs("inv", "row.description", "Valves", row_number=1),
        obs("inv", "row.commodity_code", "8481 80", row_number=1, normalized="848180"),
    )
    found = findings((*line, gross("bl", "848180")), (INV, BL))  # no limit at sea
    assert found["MASS-05"].params["reason"] == "code"


def test_pkg_03_more_packages_than_kilograms() -> None:
    found = findings((gross("cmr", "22334"), packages("cmr", "1920001")), (CMR,))
    assert found["PKG-03"].severity is Severity.CHECK
    assert found["PKG-03"].targets == ("header.packages_count",)
    assert found["PKG-03"].params["reason"] == "light"
    assert "PKG-03" not in findings((gross("cmr", "3456"), packages("cmr", "1479")), (CMR,))
    assert "PKG-03" not in findings((gross("cmr", "0"), packages("cmr", "6")), (CMR,))


def test_pkg_03_compares_count_and_mass_of_the_same_document() -> None:
    facts = (gross("inv", "100"), packages("cmr", "500"), gross("cmr", "12000"))
    assert "PKG-03" not in findings(facts, (INV, CMR))


def test_pkg_03_count_equal_to_the_gross_mass_flags_both() -> None:
    found = findings((gross("cmr", "10000"), packages("cmr", "10000")), (CMR,))
    assert found["PKG-03"].params["reason"] == "same"
    assert found["PKG-03"].targets == ("header.packages_count", "header.gross_mass_kg")


def test_pkg_03_count_shaped_like_a_commodity_code() -> None:
    found = findings((packages("cmr", "39011000"),), (CMR,))
    assert found["PKG-03"].params["reason"] == "code"


def test_findings_mark_the_header_fields() -> None:
    state = project(
        ProjectionInputs(
            documents=(CMR,),
            observations=(gross("cmr", "22334"), packages("cmr", "1920001")),
            commands=(),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )
    assert (
        "PKG-03:header.packages_count" in state.draft.header["packages_count"].decision.finding_ids
    )
