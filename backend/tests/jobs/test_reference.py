"""The reference stage: every code on the lines is looked up; a failed lookup is left out."""

from datetime import date
from decimal import Decimal
from pathlib import Path

from builders import doc, obs

from docuai.checks.catalogue import load_tolerances
from docuai.core.recording import FileRecorder, RecordingMode
from docuai.draft.precedence import load_precedence
from docuai.draft.taric import CodeLookup
from docuai.jobs.reference import code_lookups, codes_on_lines, goods_keys, measure_sets
from docuai.projection.project import ProjectionInputs, project
from docuai.reference.taric import TaricClient

RECORDINGS = Path(__file__).parents[1] / "reference" / "recordings"
STATE = project(
    ProjectionInputs(
        documents=(doc("inv", "commercial_invoice"),),
        observations=(
            obs("inv", "row.description", "Valve", row_number=1),
            obs("inv", "row.commodity_code", "8481 80 81 90", row_number=1),
            obs("inv", "row.commodity_code", "1234567890", row_number=1, page=2),  # a candidate
            obs("inv", "row.description", "Box", row_number=2),
            obs("inv", "row.commodity_code", "48", row_number=2),  # a chapter: too short
        ),
        commands=(),
        precedence=load_precedence(),
        tolerances=load_tolerances(),
    )
)


def test_chosen_codes_and_candidates_are_collected_once() -> None:
    assert set(codes_on_lines(STATE)) == {"8481808190", "1234567890"}


async def test_recorded_answers_are_returned_and_missing_ones_left_out(tmp_path: Path) -> None:
    replay = TaricClient(recorder=FileRecorder(RECORDINGS), mode=RecordingMode.REPLAY)
    found = await code_lookups(replay, STATE, date(2026, 9, 15))
    assert {(lookup.printed, lookup.status) for lookup in found} == {
        ("8481808190", "valid"),
        ("1234567890", "not_found"),
    }
    empty = TaricClient(recorder=FileRecorder(tmp_path), mode=RecordingMode.REPLAY)
    assert await code_lookups(empty, STATE, date(2026, 9, 15)) == ()


def test_goods_keys_use_the_completed_code_and_skip_lines_without_origin() -> None:
    completed = CodeLookup(
        printed="8481808190", reference_date="2026-09-15", status="valid", code="8481808190"
    )
    with_origin = project(
        ProjectionInputs(
            documents=(doc("inv", "commercial_invoice"),),
            observations=(
                obs("inv", "row.description", "Valve", row_number=1),
                obs("inv", "row.commodity_code", "8481 80 81 90", row_number=1),
                obs("inv", "row.origin", "Turkey", row_number=1),
                obs("inv", "row.description", "Granules", row_number=2),
                obs("inv", "row.commodity_code", "390311", row_number=2),
                obs("inv", "row.origin", "Mexico", row_number=2),
            ),
            commands=(),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )
    granules = CodeLookup(
        printed="390311", reference_date="2026-09-15", status="completed", code="3903110000"
    )
    assert goods_keys(with_origin, (completed, granules)) == (
        ("8481808190", "TR"),
        ("3903110000", "MX"),
    )
    assert goods_keys(STATE, ()) == ()  # no origin on these lines


async def test_measures_are_read_for_each_code_and_origin(tmp_path: Path) -> None:
    replay = TaricClient(recorder=FileRecorder(RECORDINGS), mode=RecordingMode.REPLAY)
    keys = (("8481808190", "TR"), ("1234567890", "TR"))  # the second has no recording
    (found,) = await measure_sets(replay, keys, date(2026, 9, 15))
    assert (found.code, found.origin, found.reference_date) == ("8481808190", "TR", "2026-09-15")
    third_country = next(m for m in found.measures if m.measure_type == "103")
    assert third_country.ad_valorem_percent == Decimal("2.2")
