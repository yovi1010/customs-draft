"""Packets with several invoices: totals per invoice, each line in its own invoice's currency."""

from decimal import Decimal

from builders import doc, obs, set_value

from docuai.checks.catalogue import load_tolerances
from docuai.draft.commands import Command
from docuai.draft.model import DraftState
from docuai.draft.precedence import load_precedence
from docuai.draft.valuation import ExchangeRate, Valuation
from docuai.facts.observations import Observation
from docuai.jobs.reference import currencies
from docuai.projection.project import ProjectionInputs, project

USD = ExchangeRate(currency="USD", per_eur=Decimal("1.25"), published_on="2026-09-23", source="ECB")
DOCS = (doc("a", "commercial_invoice"), doc("b", "commercial_invoice"))


def invoice(
    document_id: str, currency: str | None, total: str | None, *amounts: str
) -> tuple[Observation, ...]:
    found = [
        obs(document_id, "row.amount", amount, row_number=n) for n, amount in enumerate(amounts, 1)
    ]
    found += [
        obs(document_id, "row.description", f"Valve {n}", row_number=n)
        for n in range(1, len(amounts) + 1)
    ]
    found += [
        obs(document_id, "row.commodity_code", "8481808190", row_number=n)
        for n in range(1, len(amounts) + 1)
    ]
    found += [
        obs(document_id, "row.origin", "CN", row_number=n) for n in range(1, len(amounts) + 1)
    ]
    if currency is not None:
        found.append(obs(document_id, "header.invoice_currency", currency))
    if total is not None:
        found.append(obs(document_id, "header.invoice_total", total))
    return tuple(found)


def run(facts: tuple[Observation, ...], commands: tuple[Command, ...] = ()) -> DraftState:
    return project(
        ProjectionInputs(
            documents=DOCS,
            observations=facts,
            commands=commands,
            precedence=load_precedence(),
            tolerances=load_tolerances(),
            exchange_rates=(USD,),
        )
    )


def rules(state: DraftState, rule_id: str) -> list[str]:
    return [f.finding_id for f in state.findings if f.rule_id == rule_id]


def valuation(state: DraftState) -> Valuation:
    assert state.draft.valuation is not None
    return state.draft.valuation


def test_two_invoices_that_each_add_up_raise_no_val01() -> None:
    state = run(
        (
            *invoice("a", "EUR", "1.500,00", "1.000,00", "500,00"),
            *invoice("b", "EUR", "300,00", "300,00"),
        )
    )
    assert rules(state, "VAL-01") == []


def test_val01_names_the_invoice_whose_lines_do_not_add_up() -> None:
    state = run(
        (
            *invoice("a", "EUR", "1.500,00", "1.000,00", "500,00"),
            *invoice("b", "EUR", "350,00", "300,00"),
        )
    )
    (finding,) = [f for f in state.findings if f.rule_id == "VAL-01"]
    assert finding.targets[0] == "documents[b]"
    assert (finding.params["sum"], finding.params["total"]) == ("300.00", "350.00")
    assert finding.params["currency"] == "EUR"


def test_one_invoice_split_over_two_documents_is_compared_as_a_whole() -> None:
    state = run(
        (*invoice("a", "EUR", None, "1.000,00"), *invoice("b", "EUR", "1.500,00", "500,00"))
    )
    assert rules(state, "VAL-01") == []  # only b prints a total: it covers both


def test_each_line_is_converted_with_its_own_invoices_currency() -> None:
    state = run(
        (
            *invoice("a", "USD", "1.000,00", "1.000,00"),
            *invoice("b", "EUR", "500,00", "500,00"),
        )
    )
    found = valuation(state)
    by_currency = {line.currency: line for line in found.lines}
    assert by_currency["USD"].item_price_national == Decimal("800.00")  # 1000 USD at 1.25
    assert by_currency["USD"].rate == USD
    assert by_currency["EUR"].item_price_national == Decimal("500.00")
    assert rules(state, "VAL-02") == ["VAL-02:header.invoice_currency"]
    assert rules(state, "VAL-01") == []


def test_no_customs_value_when_a_lines_currency_cannot_be_told() -> None:
    state = run(
        (
            *invoice("a", "USD", "1.000,00", "1.000,00"),
            *invoice("b", "EUR", "500,00", "500,00"),
            obs("b", "header.invoice_currency", "GBP", page=2),
        )
    )
    assert valuation(state).lines == ()  # b states EUR and GBP: refuse rather than mix
    assert rules(state, "VAL-02") == ["VAL-02:header.invoice_currency"]


def test_a_user_set_invoice_currency_applies_to_every_line() -> None:
    facts = (*invoice("a", "USD", "1.000,00", "1.000,00"), *invoice("b", "EUR", "500,00", "500,00"))
    state = run(facts, (set_value("c1", "header.invoice_currency", "EUR", "USD"),))
    assert {line.currency for line in valuation(state).lines} == {"EUR"}


def test_lines_in_different_currencies_are_never_one_item() -> None:
    state = run(
        (
            *invoice("a", "USD", "1.000,00", "1.000,00"),
            *invoice("b", "EUR", "500,00", "500,00"),
        )
    )
    items = state.draft.items
    assert len(items) == 2  # same code and origin, but USD and EUR amounts
    assert {(item.currency, item.amount) for item in items} == {
        ("USD", Decimal("1000.00")),
        ("EUR", Decimal("500.00")),
    }


def test_the_reference_stage_fetches_a_rate_for_every_invoices_currency() -> None:
    state = run(
        (*invoice("a", "USD", "1.000,00", "1.000,00"), *invoice("b", "EUR", "500,00", "500,00"))
    )
    assert currencies(state) == ("EUR", "USD")
