"""The reference stage: every code on the lines is looked up; a failed lookup is left out."""

from datetime import date
from pathlib import Path

from builders import doc, obs

from docuai.checks.catalogue import load_tolerances
from docuai.core.recording import FileRecorder, RecordingMode
from docuai.draft.precedence import load_precedence
from docuai.jobs.reference import code_lookups, codes_on_lines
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
