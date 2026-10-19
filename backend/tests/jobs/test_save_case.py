"""Save as test case: the expected.json it writes is valid against the corpus schema."""

import json
from pathlib import Path

from builders import T0, doc, obs, row, set_value
from jsonschema import Draft202012Validator

from docuai.checks.catalogue import load_tolerances
from docuai.draft.attribution import Attribution, ErrorCategory, FoundIn
from docuai.draft.precedence import load_precedence
from docuai.draft.preparation import preparation
from docuai.draft.template import load_template
from docuai.jobs.packets import PacketView
from docuai.jobs.save_case import expected_json, notes_md
from docuai.jobs.store import PacketSummary
from docuai.projection.project import ProjectionInputs, project

SCHEMA = Path(__file__).resolve().parents[3] / "corpus" / "expected.schema.json"
LINE = row("inv", 1)


def view() -> PacketView:
    observations = (
        obs("inv", "header.invoice_total", "25.712,50"),
        obs("inv", "header.invoice_currency", "EUR"),
        obs("inv", "header.importer_name", "Real Importer Ltd"),
        obs("inv", "row.description", "PE - HDPE PIPE - HOSTALEN CRP100 BLACK", row_number=1),
        obs("inv", "row.amount", "25.712,50", row_number=1),
        obs("pl", "header.packages_count", "935"),
        obs("pl", "header.gross_mass_kg", "23.923,00"),
    )
    commands = (set_value("c1", f"lines[{LINE}].commodity_code", "3901 20 90 00", None),)
    state = project(
        ProjectionInputs(
            documents=(doc("inv", "commercial_invoice"), doc("pl", "packing_list")),
            observations=observations, commands=commands, precedence=load_precedence(),
            tolerances=load_tolerances(), template=load_template(),
        )
    )  # fmt: skip
    summary = PacketSummary(packet_id="pkt-1", name="SET_1", status="ready", created_at=T0)
    prepared = preparation(state, (), taric_date=T0.date(), extractor_versions=(), models=())
    return PacketView(packet=summary, state=state, preparation=prepared)


def test_expected_json_is_schema_valid_and_holds_the_corrected_draft() -> None:
    documents = [
        {"file": "01.pdf", "pages": "1", "type": "commercial_invoice"},
        {"file": "02.pdf", "pages": "1-2", "type": "packing_list"},
    ]
    expected = json.loads(expected_json("de-hdpe-saved", view(), documents))

    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    errors = [e.message for e in Draft202012Validator(schema).iter_errors(expected)]
    assert errors == []
    assert expected["status"] == "draft"
    assert expected["declaration_date"] == "2026-10-15"
    assert expected["header"]["packages_count"] == "935"
    assert expected["header"]["invoice_total"] == "25712.50"
    assert "importer_name" not in expected["header"]  # party fields wait for anonymising
    assert "header.importer_name" in expected["ignore"]
    (line,) = expected["lines"]
    assert line["match"] == {"description_contains": "PE - HDPE PIPE - HOSTALEN CRP100 BLACK"}
    assert line["commodity_code"] == "3901209000"  # the user's correction, not a machine value


def test_notes_say_the_packet_is_not_anonymised_and_list_the_corrections() -> None:
    correction = Attribution(
        command_id="c1", target=f"lines[{LINE}].commodity_code", field="commodity_code",
        category=ErrorCategory.MISSING_DATA, found_in=FoundIn.NOWHERE, machine_value=None,
        corrected_value="3901209000", extractor_version="v1", rule=None,
    )  # fmt: skip
    notes = notes_md("de-hdpe-saved", view(), {}, (correction,))

    assert "**Anonymised: no.**" in notes
    assert "| 3901209000 | missing_data |" in notes
