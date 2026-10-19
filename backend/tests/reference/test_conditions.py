"""TARIC measure conditions replayed from recorded UK Trade Tariff (XI) answers (no network)."""

from datetime import date
from pathlib import Path

from docuai.core.recording import FileRecorder, RecordingMode
from docuai.reference.conditions import ConditionsClient

ON = date(2026, 10, 15)
CLIENT = ConditionsClient(
    recorder=FileRecorder(Path(__file__).parent / "recordings"), mode=RecordingMode.REPLAY
)


async def test_conditions_carry_their_documents_and_alternatives() -> None:
    found = await CLIENT.conditions("0808108090", "TR", ON)  # apples
    assert found is not None
    by_type = {c.measure_type: c for c in found.conditions}
    organic = by_type["750"]  # import control of organic products
    assert [o.documents for o in organic.options] == [("C644",), ("Y929",)]
    assert organic.otherwise == ("09",)  # import/export not allowed after control
    assert {c.code for c in organic.certificates} == {"C644", "Y929"}
    plants = by_type["415"]  # official control of plants: CHED-PP or an exemption
    assert ("C085",) in [o.documents for o in plants.options]
    assert by_type["695"].otherwise == ("01",)  # an additional duty, not a requirement


async def test_a_measure_that_excludes_the_origin_does_not_apply() -> None:
    found = await CLIENT.conditions("0808108090", "CH", ON)
    assert found is not None
    assert "750" not in {c.measure_type for c in found.conditions}  # CH is excluded


async def test_a_proof_of_origin_can_be_one_option_and_a_code_may_have_none() -> None:
    found = await CLIENT.conditions("4403110000", "UA", ON)  # wood: EUR.1 is one option
    assert found is not None
    assert any(("N954",) in [o.documents for o in c.options] for c in found.conditions)
    pvc = await CLIENT.conditions("3904100080", "BE", ON)
    assert pvc is not None
    assert pvc.conditions == ()


async def test_a_code_the_service_doesnt_know_is_unknown() -> None:
    assert await CLIENT.conditions("2204219300", "FR", ON) is None
