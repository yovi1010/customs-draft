"""Service invoices: customs value up to entry, VAT base after entry, some in neither."""

from decimal import Decimal

from builders import doc, obs

from docuai.checks.catalogue import load_tolerances
from docuai.draft.documents import DocumentInfo
from docuai.draft.model import DraftState
from docuai.draft.precedence import load_precedence
from docuai.draft.valuation import ExchangeRate, ServiceValue, Valuation
from docuai.facts.observations import Observation
from docuai.projection.project import ProjectionInputs, project


def invoice(incoterm: str) -> tuple[Observation, ...]:
    return (
        obs("inv", "header.invoice_currency", "EUR"),
        obs("inv", "header.incoterm", incoterm),
        obs("inv", "row.description", "Perlite", row_number=1),
        obs("inv", "row.amount", "1.000,00", row_number=1),
        obs("inv", "row.gross_mass_kg", "300", row_number=1, normalized="300"),
    )


def service(
    document_id: str,
    number: int,
    kind: str,
    amount: str,
    to: tuple[str, str | None] | None = None,
    start: tuple[str, str | None] | None = None,
) -> tuple[Observation, ...]:
    """A service line; places as (printed, the model's country)."""
    found = [
        obs(document_id, "service.description", f"{kind} {number}", row_number=number,
            normalized=kind),
        obs(document_id, "service.amount", amount, row_number=number),
    ]  # fmt: skip
    for key, place in (("service.to_place", to), ("service.from_place", start)):
        if place is not None:
            found.append(obs(document_id, key, place[0], row_number=number, normalized=place[1]))
    return tuple(found)


def run(facts: tuple[Observation, ...], *docs: DocumentInfo) -> DraftState:
    return project(
        ProjectionInputs(
            documents=(doc("inv", "commercial_invoice"), *docs),
            observations=facts,
            commands=(),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )


def valuation(state: DraftState) -> Valuation:
    assert state.draft.valuation is not None
    return state.draft.valuation


def placed(state: DraftState) -> list[tuple[str, str, Decimal | None]]:
    return [(s.treatment, s.reason, s.amount) for s in valuation(state).services]


def rules(state: DraftState) -> set[str]:
    return {f.rule_id for f in state.findings}


FWD = doc("fwd", "freight_invoice")
TRUCK = doc("truck", "freight_invoice")
# Port charges at Varna (0 % VAT) and trucking from Varna to Devnya (20 % VAT): like the
# carrier agent's two invoices in tr-soap-noodles-sea-2020.
PORT = (
    *service("fwd", 1, "handling", "381,39", to=("VARNA WEST TERMINAL", "BG")),
    *service("fwd", 2, "documentation", "68,45", to=("Varna, Bulgaria", None)),
    obs("fwd", "document.vat_rate", "0"),
)
TRUCKING = (
    *service("truck", 1, "transport", "234,70", start=("VARNA", "BG"), to=("DEVNYA", "BG")),
    obs("truck", "document.vat_rate", "20"),
)


def test_costs_after_entry_go_into_the_vat_base_only() -> None:
    state = run((*invoice("CIF"), *PORT, *TRUCKING), FWD, TRUCK)
    assert placed(state) == [
        ("vat_base", "after_entry", Decimal("381.39")),
        ("vat_base", "after_entry", Decimal("68.45")),
        ("neither", "vat_charged", Decimal("234.70")),  # already charged with Bulgarian VAT
    ]
    assert valuation(state).freight is None
    vat = state.draft.vat_base
    assert vat is not None
    assert (vat.customs_value, vat.duty, vat.incidental) == (
        Decimal("1000.00"), Decimal(0), Decimal("449.84"),
    )  # fmt: skip
    assert vat.total == Decimal("1449.84")
    assert vat.duty_complete is False  # no TARIC measure in this test


def test_after_entry_costs_are_not_added_to_the_customs_value_under_fca() -> None:
    state = run((*invoice("FCA"), *PORT), FWD)
    assert valuation(state).freight is None
    assert valuation(state).lines[0].customs_value == Decimal("1000.00")


def test_carriage_outside_the_union_is_added_when_the_incoterm_leaves_it_out() -> None:
    sea = service("fwd", 1, "transport", "500", start=("Mersin", "TR"), to=("Istanbul", "TR"))
    state = run((*invoice("FOB"), *sea), FWD)
    assert placed(state) == [("customs_value", "before_entry", Decimal("500.00"))]
    assert valuation(state).lines[0].customs_value == Decimal("1500.00")
    assert not {"SVC-01", "SVC-02"} & rules(state)
    included = run((*invoice("CFR"), *sea), FWD)
    assert placed(included) == [("neither", "in_price", Decimal("500.00"))]


def test_a_route_across_the_border_is_added_in_full_with_a_check() -> None:
    road = service(
        "fwd", 1, "transport", "1250", start=("TURKEY - ARNAVUTKOY", "TR"),
        to=("BULGARIA - HASKOVO", "BG"),
    )  # fmt: skip
    state = run((*invoice("FCA"), *road), FWD)
    assert placed(state) == [("customs_value", "across_entry", Decimal("1250.00"))]
    assert valuation(state).freight == Decimal("1250.00")
    finding = next(f for f in state.findings if f.rule_id == "SVC-01")
    assert finding.targets == ("header.invoice_total",)
    assert finding.params["amount"] == "1250.00"
    vat = state.draft.vat_base
    assert vat is not None
    assert vat.total == Decimal("2250.00")  # via the customs value


def test_a_printed_country_wins_over_the_models_reading() -> None:
    printed = service("fwd", 1, "storage", "10", to=("Hamburg, Germany", "TR"))
    assert placed(run((*invoice("EXW"), *printed), FWD))[0][:2] == ("vat_base", "after_entry")


def test_an_unknown_place_keeps_the_amount_in_the_customs_value_with_a_check() -> None:
    state = run((*invoice("EXW"), *service("fwd", 1, "handling", "40")), FWD)
    assert placed(state) == [("customs_value", "place_unknown", Decimal("40.00"))]
    assert "SVC-02" in rules(state)


def test_an_unknown_place_on_an_invoice_charging_vat_is_after_entry() -> None:
    on_carriage = (
        *service("fwd", 1, "transport", "661,07", to=("VARNA, BULGARIA", "BG")),
        obs("fwd", "document.vat_rate", "20"),
    )
    state = run((*invoice("FCA"), *on_carriage), FWD)
    assert placed(state) == [("neither", "vat_charged", Decimal("661.07"))]
    assert valuation(state).freight is None


def test_a_line_without_a_currency_takes_the_documents() -> None:
    facts = (
        *invoice("EXW"),
        *service("fwd", 1, "transport", "3 559,60", start=("Gaziantep", "TR"), to=("Varna", "BG")),
        obs("fwd", "document.currency", "лв."),
    )
    rate = ExchangeRate(currency="BGN", per_eur=Decimal("1.95583"), published_on=None, source="ECB")
    state = project(
        ProjectionInputs(
            documents=(doc("inv", "commercial_invoice"), FWD),
            observations=facts,
            commands=(),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
            exchange_rates=(rate,),
        )
    )
    # 3559.60 BGN, not USD
    assert placed(state) == [("customs_value", "across_entry", Decimal("1819.99"))]


def test_a_total_without_service_lines_is_read_as_one_carriage_of_unknown_route() -> None:
    total = (obs("fwd", "document.amount", "280,00"), obs("fwd", "document.currency", "EUR"))
    state = run((*invoice("EXW"), *total), FWD)
    assert placed(state) == [("customs_value", "place_unknown", Decimal("280.00"))]
    assert "INC-01" not in rules(state)


def test_fixed_kinds_ignore_the_place() -> None:
    facts = (
        *invoice("FCA"),
        *service("fwd", 1, "customs_clearance", "60", to=("Sofia", "BG")),
        *service("fwd", 2, "duties_taxes", "300", to=("Sofia", "BG")),
        *service("fwd", 3, "other", "5"),
    )
    assert [p[:2] for p in placed(run(facts, FWD))] == [
        ("vat_base", "kind_vat_base"), ("neither", "kind_neither"), ("neither", "kind_neither"),
    ]  # fmt: skip


def test_a_document_of_another_type_has_no_service_lines() -> None:
    other = doc("fwd", "other")
    state = run((*invoice("CIF"), *PORT), other)
    assert valuation(state).services == ()
    assert state.draft.vat_base is not None
    assert state.draft.vat_base.incidental == Decimal(0)


def test_every_service_value_keeps_its_observations() -> None:
    state = run((*invoice("CIF"), *PORT), FWD)
    first: ServiceValue = valuation(state).services[0]
    assert len(first.observation_ids) == 3  # description, amount, place
