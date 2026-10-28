"""READ-01: a second reading of a read page that differs from the first (draft/slots.py)."""

from decimal import Decimal

from builders import doc, obs

from docuai.checks.catalogue import load_tolerances
from docuai.draft.commands import SetDocumentType
from docuai.draft.field_keys import second_reading_key
from docuai.draft.model import DraftState, FieldStatus
from docuai.draft.paths import DocumentPath, parse_target
from docuai.draft.precedence import load_precedence
from docuai.facts.observations import Observation
from docuai.projection.project import ProjectionInputs, project

INV, CMR = doc("inv", "commercial_invoice"), doc("cmr", "cmr")


def run(observations: list[Observation], commands: tuple[SetDocumentType, ...] = ()) -> DraftState:
    return project(
        ProjectionInputs(
            documents=(INV, CMR),
            observations=(obs("inv", "row.amount", "10,00", row_number=1), *observations),
            commands=commands,
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )


def second(first: Observation, raw: str) -> Observation:
    return obs(
        first.source.document_id, second_reading_key(first.field_key), raw, extractor="second_look"
    )


def read01(state: DraftState) -> dict[str, dict[str, str]]:
    return {f.finding_id: dict(f.params) for f in state.findings if f.rule_id == "READ-01"}


def test_a_different_number_marks_the_field_and_offers_the_second_reading() -> None:
    gross = obs("cmr", "header.gross_mass_kg", "1.355")
    state = run([gross, second(gross, "1.655")])
    field = state.draft.header["gross_mass_kg"]
    assert field.value == Decimal(1355)
    assert field.status is FieldStatus.CHECK
    assert field.decision.candidates[0].second_reading == Decimal(1655)
    finding = next(f for f in state.findings if f.rule_id == "READ-01")
    assert finding.params == {"field": "gross_mass_kg", "value": "1.355", "second": "1655"}
    assert finding.actions[0].kind == "SetValue"
    assert finding.actions[0].payload == {"value": "1655"}


def test_the_same_value_written_otherwise_is_no_difference() -> None:
    gross = obs("cmr", "header.gross_mass_kg", "1.355,00")
    kind = obs("cmr", "header.packages_kind", "PALLETS")
    state = run([gross, second(gross, "1355"), kind, second(kind, "pallets")])
    assert read01(state) == {}
    assert state.draft.header["gross_mass_kg"].status is FieldStatus.AUTO


def test_a_mass_read_in_tonnes_gets_the_same_conversion() -> None:
    gross = obs("cmr", "header.gross_mass_kg", "22,84", normalized="22840")
    state = run([gross, second(gross, "22,48")])
    candidate = state.draft.header["gross_mass_kg"].decision.candidates[0]
    assert candidate.second_reading == Decimal(22480)


def test_an_unreadable_second_reading_is_no_difference() -> None:
    count = obs("cmr", "header.packages_count", "18")
    assert read01(run([count, second(count, "eighteen bags")])) == {}


def test_names_differ_only_when_neither_holds_the_other() -> None:
    same = obs("cmr", "document.consignee", "BRT Spa")
    other = obs("cmr", "document.shipper", "UAB Fantransa")
    state = run([same, second(same, "BRT S.p.A. Fil. 166"), other, second(other, "Belron Italy")])
    assert read01(state) == {
        "READ-01:documents[cmr].shipper": {
            "field": "shipper",
            "value": "UAB Fantransa",
            "second": "Belron Italy",
        }
    }
    assert parse_target("documents[cmr].shipper") == DocumentPath(
        document_id="cmr", attribute="shipper"
    )


def test_a_second_reading_survives_a_type_change() -> None:
    gross = obs("cmr", "header.gross_mass_kg", "1.355", extractor="extract_transport")
    retype = SetDocumentType(
        command_id="c1", packet_id="p", actor="usr-1", created_at=gross.created_at,
        target="documents[cmr].type", doc_type="bill_of_lading", before="cmr",
    )  # fmt: skip
    state = run([gross, second(gross, "1.655")], (retype,))
    assert "READ-01:header.gross_mass_kg" in read01(state)
