from decimal import Decimal

import pytest
from builders import T0, doc, obs, row

from docuai.checks.catalogue import Tolerance, load_tolerances
from docuai.draft.commands import Command, ExcludeDocument, SetDocumentType
from docuai.draft.documents import DocumentInfo
from docuai.draft.findings import Severity
from docuai.draft.model import DraftState, FieldStatus, FileFailure
from docuai.draft.precedence import load_precedence
from docuai.facts.observations import Observation
from docuai.projection.project import ProjectionInputs, project

INV, PL = doc("inv", "commercial_invoice"), doc("pl", "packing_list")


def run(observations: list[Observation]) -> DraftState:
    return project(
        ProjectionInputs(
            documents=(INV, PL),
            observations=tuple(observations),
            commands=(),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )


def line(
    n: int, amount: str, net: str | None = None, gross: str | None = None
) -> list[Observation]:
    found = [obs("inv", "row.amount", amount, row_number=n)]
    if net is not None:
        found.append(obs("inv", "row.net_mass_kg", net, row_number=n))
    if gross is not None:
        found.append(obs("inv", "row.gross_mass_kg", gross, row_number=n))
    return found


def test_tolerance_uses_the_larger_of_absolute_and_relative() -> None:
    tolerance = Tolerance(absolute=Decimal("0.01"), relative=Decimal("0.02"))
    assert tolerance.allows(Decimal(102), Decimal(100))
    assert not tolerance.allows(Decimal("102.01"), Decimal(100))


def test_mass02_flags_line_and_total() -> None:
    state = run(
        line(1, "10,00", net="120", gross="100")
        + line(2, "10,00", net="50", gross="60")
        + [obs("pl", "header.gross_mass_kg", "150"), obs("inv", "header.invoice_total", "20,00")]
    )
    ids = {f.finding_id for f in state.findings}
    assert f"MASS-02:lines[{row('inv', 1)}].net_mass_kg" in ids
    assert "MASS-02:header.gross_mass_kg" in ids  # Σ net 170 > gross 150
    assert f"MASS-02:lines[{row('inv', 2)}].net_mass_kg" not in ids


@pytest.mark.parametrize(
    ("total", "raised"), [("2.000,00", False), ("2.000,01", False), ("2.000,50", True)]
)
def test_val01_compares_line_sum_with_invoice_total(total: str, raised: bool) -> None:
    state = run(
        line(1, "1.200,00") + line(2, "800,00") + [obs("inv", "header.invoice_total", total)]
    )
    found = [f for f in state.findings if f.rule_id == "VAL-01"]
    assert bool(found) is raised
    if found:
        assert found[0].params["difference"] == "-0.50"
        assert found[0].impact == Decimal("0.50")
        assert found[0].severity is Severity.DECISION


def test_val01_waits_for_every_line_amount() -> None:
    state = run(
        [
            *line(1, "1.200,00"),
            obs("inv", "row.description", "no amount", row_number=2),
            obs("inv", "header.invoice_total", "9.999,00"),
        ]
    )
    assert not [f for f in state.findings if f.rule_id == "VAL-01"]


def blockers(
    documents: list[DocumentInfo],
    commands: list[Command] | None = None,
    observations: tuple[Observation, ...] = (),
    rule_id: str = "BLK-01",
) -> list[str]:
    state = project(
        ProjectionInputs(
            documents=tuple(documents),
            observations=observations,
            commands=tuple(commands or ()),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )
    return [f.finding_id for f in state.findings if f.rule_id == rule_id]


def test_blk01_fires_when_no_document_is_invoice_like() -> None:
    assert blockers([PL, doc("cmr", "cmr")]) == ["BLK-01:packet"]
    assert blockers([INV, PL]) == []
    assert blockers([doc("pf", "proforma_invoice")]) == []
    assert blockers([]) == []  # nothing read yet


def test_blk01_follows_document_commands() -> None:
    exclude = ExcludeDocument(
        command_id="c1", packet_id="p", actor="usr-1", created_at=T0, target="documents[inv]"
    )
    retype = SetDocumentType(
        command_id="c2", packet_id="p", actor="usr-1", created_at=T0,
        target="documents[pl].type", doc_type="commercial_invoice",
    )  # fmt: skip
    assert blockers([INV, PL], [exclude]) == ["BLK-01:packet"]
    assert blockers([INV, PL], [exclude, retype]) == []


def test_blk02_fires_when_an_invoice_gives_no_goods_lines() -> None:
    assert blockers([INV, PL], rule_id="BLK-02") == ["BLK-02:packet"]
    row = (obs("inv", "row.description", "Ball valve", row_number=1),)
    assert blockers([INV, PL], observations=row, rule_id="BLK-02") == []
    assert blockers([PL], rule_id="BLK-02") == []  # no invoice: that is BLK-01


def test_blk03_fires_when_no_file_could_be_read() -> None:
    def blk03(documents: tuple[DocumentInfo, ...], unreadable: tuple[str, ...]) -> list[str]:
        state = project(
            ProjectionInputs(
                documents=documents,
                observations=(),
                commands=(),
                precedence=load_precedence(),
                tolerances=load_tolerances(),
                unreadable_files=unreadable,
            )
        )
        return [f.finding_id for f in state.findings if f.rule_id == "BLK-03"]

    assert blk03((), ("scan.pdf",)) == ["BLK-03:packet"]
    assert blk03((INV,), ("scan.pdf",)) == []  # something was read
    assert blk03((), ()) == []  # nothing dropped yet


def test_cit01_flags_a_chosen_value_its_line_does_not_print() -> None:
    unverified = obs("inv", "header.invoice_total", "20,00").model_copy(
        update={"verified": False, "confidence": Decimal("0.50")}
    )
    state = run([*line(1, "20,00"), unverified, obs("pl", "header.gross_mass_kg", "150")])
    found = {f.finding_id: f for f in state.findings if f.rule_id == "CIT-01"}
    assert list(found) == ["CIT-01:header.invoice_total"]
    assert found["CIT-01:header.invoice_total"].params["value"] == "20,00"
    assert state.draft.header["invoice_total"].status is FieldStatus.CHECK


def test_num01_flags_a_chosen_number_that_reads_two_ways() -> None:
    two_ways = obs("inv", "header.gross_mass_kg", "22.000").model_copy(
        update={"ambiguous_number": True, "confidence": Decimal("0.50")}
    )
    state = run([*line(1, "20,00"), two_ways])
    found = {f.finding_id: f for f in state.findings if f.rule_id == "NUM-01"}
    assert list(found) == ["NUM-01:header.gross_mass_kg"]
    assert found["NUM-01:header.gross_mass_kg"].params["value"] == "22.000"
    quiet = run([*line(1, "20,00"), obs("inv", "header.gross_mass_kg", "22.000")])
    assert not [f for f in quiet.findings if f.rule_id == "NUM-01"]


def test_cit01_is_quiet_when_the_user_or_a_verified_source_decides() -> None:
    state = run([*line(1, "20,00"), obs("inv", "header.invoice_total", "20,00")])
    assert not [f for f in state.findings if f.rule_id == "CIT-01"]


def test_doc04_and_doc05_report_what_could_not_be_read() -> None:
    failed = (FileFailure(name="cmr.pdf", reason="provider returned 503"),)
    broken = DocumentInfo(document_id="pl", doc_type="packing_list", error="KeyError: 'p9L1'")
    state = project(
        ProjectionInputs(
            documents=(INV, broken),
            observations=tuple(line(1, "20,00")),
            commands=(),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
            failed_files=failed,
        )
    )
    found = {f.finding_id: f for f in state.findings}
    assert found["DOC-04:packet"].params == {
        "files": "cmr.pdf: provider returned 503",
        "count": "1",
    }
    assert found["DOC-05:documents[pl]"].params == {
        "type": "packing_list",
        "reason": "KeyError: 'p9L1'",
    }
    assert found["DOC-04:packet"].severity is Severity.DECISION
    assert not [f for f in state.findings if f.rule_id.startswith("BLK")]


def test_blk03_counts_a_failed_file_when_nothing_was_read() -> None:
    state = project(
        ProjectionInputs(
            documents=(),
            observations=(),
            commands=(),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
            failed_files=(FileFailure(name="a.pdf", reason="RuntimeError: boom"),),
        )
    )
    ids = {f.finding_id: f for f in state.findings}
    assert ids["BLK-03:packet"].params["files"] == "a.pdf (RuntimeError: boom)"
    assert "DOC-04:packet" not in ids
