"""Step 6: the indicative duty per line, from TARIC measures, value and proof of origin."""

from decimal import Decimal

from builders import doc, obs

from docuai.checks.catalogue import load_tolerances
from docuai.draft.model import DraftState
from docuai.draft.precedence import load_precedence
from docuai.draft.taric import Measure, MeasureSet
from docuai.facts.observations import Observation
from docuai.projection.project import ProjectionInputs, project

CODE = "3904100080"
FACTS = (
    obs("inv", "header.invoice_currency", "EUR"),
    obs("inv", "row.description", "PVC granules", row_number=1),
    obs("inv", "row.amount", "2.000,00", row_number=1),
    obs("inv", "row.commodity_code", CODE, row_number=1),
    obs("inv", "row.origin", "Turkey", row_number=1),
)
ATR = (obs("atr", "document.number", "A 123456"),)


def measure(kind: str, rate: str, percent: str | None) -> Measure:
    return Measure(
        measure_type=kind,
        description=f"measure {kind}",
        duty_rate=rate,
        ad_valorem_percent=Decimal(percent) if percent is not None else None,
        additional_code=None,
    )


TR = MeasureSet(
    code=CODE,
    origin="TR",
    reference_date="2026-10-15",
    measures=(measure("103", "6.500 % ", "6.5"), measure("106", "0.000 % ", "0")),
)


def run(facts: tuple[Observation, ...], sets: tuple[MeasureSet, ...] = (TR,)) -> DraftState:
    return project(
        ProjectionInputs(
            documents=(doc("inv", "commercial_invoice"), doc("atr", "atr")),
            observations=facts,
            commands=(),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
            measures=sets,
        )
    )


def test_without_proof_of_origin_the_third_country_duty_applies() -> None:
    (duty,) = run(FACTS).draft.duties
    assert (duty.measure_type, duty.percent, duty.preference) == ("103", Decimal("6.5"), False)
    assert duty.amount == Decimal("130.00")  # 6.5 % of the customs value 2000.00


def test_an_atr_in_the_packet_gives_the_customs_union_rate() -> None:
    (duty,) = run((*FACTS, *ATR)).draft.duties
    assert (duty.measure_type, duty.preference, duty.amount) == ("106", True, Decimal("0.00"))


def test_a_specific_duty_has_a_rate_but_no_amount() -> None:
    specific = TR.model_copy(update={"measures": (measure("103", "3.000 EUR", None),)})
    (duty,) = run(FACTS, (specific,)).draft.duties
    assert (duty.duty_rate, duty.amount) == ("3.000 EUR", None)


def test_no_measures_for_the_code_and_origin_means_no_estimate() -> None:
    other = TR.model_copy(update={"origin": "CN"})
    assert run(FACTS, (other,)).draft.duties == ()
