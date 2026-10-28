"""A transport document of an earlier leg (before the goods were re-loaded) is not used."""

from builders import doc, obs

from docuai.checks.catalogue import load_tolerances
from docuai.draft.model import DraftState
from docuai.draft.precedence import load_precedence
from docuai.facts.observations import Observation
from docuai.projection.project import ProjectionInputs, project

INVOICE = "extract_invoice"
TRANSPORT = "extract_transport"
DOCUMENTS = (
    doc("inv", "commercial_invoice"),
    doc("pl", "packing_list"),
    doc("road", "cmr"),
    doc("sea", "bill_of_lading"),
)
SHIPMENT = (
    obs("inv", "header.exporter_name", "Anatolia Polymer Trade A.S.", extractor=INVOICE),
    obs("inv", "header.importer_name", "Balkan Pipes Ltd", extractor=INVOICE),
    obs("inv", "header.invoice_total", "25.712,50", extractor=INVOICE),
    obs("inv", "row.description", "HDPE compound", row_number=1, extractor=INVOICE),
    obs("pl", "header.packages_count", "935", extractor="extract_packing_list"),
    obs("pl", "header.packages_kind", "BAGS", extractor="extract_packing_list"),
    obs("pl", "header.gross_mass_kg", "23.923,00", extractor="extract_packing_list"),
    obs("road", "document.consignee", "BALKAN PIPES LTD", extractor=TRANSPORT),
    obs("road", "header.packages_count", "935", extractor=TRANSPORT),
    obs("road", "header.packages_kind", "BAGS", extractor=TRANSPORT),
    obs("road", "header.gross_mass_kg", "23.923,00", extractor=TRANSPORT),
)


def sea_leg(dispatch: str, consignee: str) -> tuple[Observation, ...]:
    return (
        obs("sea", "header.country_of_dispatch", dispatch, extractor=TRANSPORT),
        obs("sea", "document.consignee", consignee, extractor=TRANSPORT),
        obs("sea", "header.packages_count", "990", extractor=TRANSPORT),
        obs("sea", "header.packages_kind", "BAGS", extractor=TRANSPORT),
        obs("sea", "header.gross_mass_kg", "25.330,50", extractor=TRANSPORT),
    )


def run(road_dispatch: str, sea: tuple[Observation, ...]) -> DraftState:
    road = obs("road", "header.country_of_dispatch", road_dispatch, extractor=TRANSPORT)
    return project(
        ProjectionInputs(
            documents=DOCUMENTS,
            observations=(*SHIPMENT, road, *sea),
            commands=(),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )


def rules(state: DraftState) -> list[str]:
    return sorted(f.rule_id for f in state.findings if f.rule_id in {"PKG-01", "MASS-01"})


def upstream(state: DraftState) -> dict[str, str | None]:
    return {d.document_id: d.upstream_of for d in state.documents}


def test_a_sea_leg_before_the_truck_that_enters_the_customs_territory_is_not_used() -> None:
    state = run("TÜRKİYE", sea_leg("Antwerp, Belgium", "TO ORDER"))
    assert upstream(state)["sea"] == "road"
    assert rules(state) == []
    doc03 = [f for f in state.findings if f.rule_id == "DOC-03"]
    assert [f.params for f in doc03] == [{"kind": "leg"}]
    assert state.draft.header["country_of_dispatch"].value == "TR"


def test_a_sea_leg_that_enters_the_customs_territory_itself_is_used() -> None:
    # Shanghai to Koper by sea, then Koper to the buyer by road: the B/L is the leg that
    # brings the goods in, so its totals are this shipment's and are compared.
    state = run("Koper, Slovenia", sea_leg("Shanghai, China", "TO ORDER"))
    assert upstream(state)["sea"] is None
    assert rules(state) == ["MASS-01", "PKG-01"]


def test_a_leg_to_the_buyer_is_used_whatever_its_country_of_dispatch() -> None:
    state = run("TÜRKİYE", sea_leg("Antwerp, Belgium", "Balkan Pipes Ltd."))
    assert upstream(state)["sea"] is None
    assert rules(state) == ["MASS-01", "PKG-01"]
