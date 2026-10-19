"""Step 6: customs value per line, with freight and insurance the Incoterm leaves out."""

from decimal import Decimal

from builders import doc, obs, set_value

from docuai.checks.catalogue import load_tolerances
from docuai.draft.commands import Command
from docuai.draft.model import DraftState
from docuai.draft.precedence import load_precedence
from docuai.draft.valuation import ExchangeRate, Valuation, load_valuation_rules
from docuai.facts.observations import Observation
from docuai.projection.project import ProjectionInputs, project

USD = ExchangeRate(currency="USD", per_eur=Decimal("1.25"), published_on="2026-09-23", source="ECB")
RULES = load_valuation_rules()
DOCS = (
    doc("inv", "commercial_invoice"),
    doc("fr", "freight_invoice"),
    doc("prem", "freight_invoice"),
    doc("ins", "insurance"),
)


def invoice(currency: str, incoterm: str) -> tuple[Observation, ...]:
    return (
        obs("inv", "header.invoice_currency", currency),
        obs("inv", "header.incoterm", incoterm),
        obs("inv", "row.description", "Valve", row_number=1),
        obs("inv", "row.amount", "1.000,00", row_number=1),
        obs("inv", "row.gross_mass_kg", "300", row_number=1, normalized="300"),
        obs("inv", "row.description", "Flange", row_number=2),
        obs("inv", "row.amount", "250,00", row_number=2),
        obs("inv", "row.gross_mass_kg", "100", row_number=2, normalized="100"),
    )


# A freight invoice with a total and no service lines: one line, place unknown (SVC-02).
FREIGHT = (obs("fr", "document.amount", "200,00"), obs("fr", "document.currency", "EUR"))
# An insurance premium as a service line; a certificate's amount is the insured value.
INSURANCE = (
    obs("prem", "service.description", "Cargo insurance", row_number=1, normalized="insurance"),
    obs("prem", "service.amount", "12,50", row_number=1),
    obs("prem", "service.currency", "USD", row_number=1),
)
CERTIFICATE = (obs("ins", "document.amount", "12,50"), obs("ins", "document.currency", "USD"))


def run(
    facts: tuple[Observation, ...],
    rates: tuple[ExchangeRate, ...] = (USD,),
    commands: tuple[Command, ...] = (),
) -> DraftState:
    return project(
        ProjectionInputs(
            documents=DOCS,
            observations=facts,
            commands=commands,
            precedence=load_precedence(),
            tolerances=load_tolerances(),
            exchange_rates=rates,
            valuation_rules=RULES,
        )
    )


def valuation(state: DraftState) -> Valuation:
    assert state.draft.valuation is not None
    return state.draft.valuation


def test_exw_adds_freight_by_mass_and_insurance_by_value_in_euro() -> None:
    found = valuation(run((*invoice("USD", "EXW"), *FREIGHT, *INSURANCE)))
    assert (found.freight, found.insurance) == (Decimal("200.00"), Decimal("10.00"))
    first, second = found.lines
    assert first.item_price_national == Decimal("800.00")  # 1000 USD at 1.25 per euro
    assert [a.amount for a in first.additions] == [Decimal("150.00"), Decimal("8.00")]
    assert {a.code for a in first.additions} == {"AK"}
    assert first.customs_value == Decimal("958.00")
    assert second.customs_value == Decimal("200.00") + Decimal("50.00") + Decimal("2.00")
    assert first.statistical_value == first.customs_value


def test_cif_includes_freight_and_insurance_so_nothing_is_added() -> None:
    found = valuation(run((*invoice("USD", "CIF"), *FREIGHT, *INSURANCE)))
    assert (found.freight, found.insurance) == (None, None)
    assert [line.customs_value for line in found.lines] == [Decimal("800.00"), Decimal("200.00")]


def test_cfr_adds_only_insurance() -> None:
    found = valuation(run((*invoice("EUR", "CFR"), *FREIGHT, *INSURANCE)))
    assert (found.freight, found.insurance) == (None, Decimal("10.00"))
    assert found.lines[0].item_price_national == Decimal("1000.00")


def test_a_missing_rate_leaves_the_value_out_and_raises_val03() -> None:
    state = run((*invoice("USD", "EXW"), *FREIGHT), rates=())
    assert valuation(state).missing_rates == ("USD",)
    assert valuation(state).lines == ()
    assert "VAL-03" in {f.rule_id for f in state.findings}
    assert "VAL-03" not in {f.rule_id for f in run(invoice("USD", "EXW")).findings}


def test_a_user_edit_of_the_item_price_is_valued() -> None:
    state = run(invoice("EUR", "DAP"))
    target = f"lines[{state.draft.lines[1].line_key}].amount"
    edited = run(invoice("EUR", "DAP"), commands=(set_value("c1", target, "300", "250.00"),))
    assert valuation(edited).lines[1].customs_value == Decimal("300.00")


def test_no_invoice_currency_means_no_valuation() -> None:
    facts = tuple(o for o in invoice("EUR", "EXW") if o.field_key != "header.invoice_currency")
    assert run(facts).draft.valuation is None


def test_the_shipped_rules_add_no_insurance_from_a_certificate() -> None:
    state = project(
        ProjectionInputs(
            documents=DOCS,
            observations=(*invoice("USD", "EXW"), *CERTIFICATE),
            commands=(),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
            exchange_rates=(USD,),
        )
    )
    assert valuation(state).insurance is None
