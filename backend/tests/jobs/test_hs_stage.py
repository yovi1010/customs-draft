"""The hs_suggest stage: which lines are classified, and declarable codes from TARIC."""

from datetime import date
from pathlib import Path

from builders import doc, obs

from docuai.checks.catalogue import load_tolerances
from docuai.core.recording import FileRecorder, RecordingMode
from docuai.draft.precedence import load_precedence
from docuai.draft.taric import CodeLookup
from docuai.jobs.hs_stage import TaricDeclarable, goods_to_classify
from docuai.projection.project import ProjectionInputs, project
from docuai.reference.taric import TaricClient

RECORDINGS = Path(__file__).parents[1] / "reference" / "recordings"
ON = date(2026, 9, 15)
STATE = project(
    ProjectionInputs(
        documents=(doc("inv", "commercial_invoice"),),
        observations=(
            obs("inv", "row.description", "Expanded perlite", row_number=1),  # no code
            obs("inv", "row.description", "Ball valve", row_number=2),
            obs("inv", "row.commodity_code", "8481808190", row_number=2),  # valid
            obs("inv", "row.description", "Unknown", row_number=3),
            obs("inv", "row.commodity_code", "1234567890", row_number=3),  # TARIC: not found
            obs("inv", "row.origin", "Turkey", row_number=3),
        ),
        commands=(),
        precedence=load_precedence(),
        tolerances=load_tolerances(),
    )
)


def test_lines_without_a_code_or_with_an_unknown_one_are_classified() -> None:
    lookups = (
        CodeLookup(
            printed="8481808190", reference_date=ON.isoformat(), status="valid", code="8481808190"
        ),
        CodeLookup(printed="1234567890", reference_date=ON.isoformat(), status="not_found"),
    )
    goods = goods_to_classify(STATE, lookups)
    assert [(g.description, g.origin) for g in goods] == [
        ("Expanded perlite", None),
        ("Unknown", "TR"),
    ]


async def test_declarable_codes_under_a_subheading_come_from_taric() -> None:
    declarable = TaricDeclarable(
        TaricClient(recorder=FileRecorder(RECORDINGS), mode=RecordingMode.REPLAY)
    )
    codes = await declarable.under("390410", ON)
    assert [c.code for c in codes] == ["3904100015", "3904100025", "3904100080", "3904100085"]
    assert all(c.declarable and c.description for c in codes)


async def test_declarable_codes_under_a_heading_come_from_the_nomenclature() -> None:
    declarable = TaricDeclarable(
        TaricClient(recorder=FileRecorder(RECORDINGS), mode=RecordingMode.REPLAY)
    )
    codes = [c.code for c in await declarable.under("6806", ON)]
    assert "6806209000" in codes
    assert codes == sorted(codes)
    assert len(codes) == len(set(codes))


def test_a_printed_code_with_several_completions_is_ranked() -> None:
    lookups = (CodeLookup(printed="8481808190", reference_date=ON.isoformat(), status="ambiguous"),)
    goods = goods_to_classify(STATE, lookups)
    assert [(g.description, g.printed) for g in goods] == [
        ("Expanded perlite", None),
        ("Ball valve", "8481808190"),
    ]  # "Unknown" has no TARIC answer here, so it isn't classified
