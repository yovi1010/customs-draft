"""M0 exit tests: user edits survive re-projection; orphaned and stale edits become findings."""

from decimal import Decimal

from builders import T0, doc, obs, row, set_value

from docuai.checks.catalogue import load_tolerances
from docuai.draft.commands import AcceptFinding, Command, Revert
from docuai.draft.model import DraftState, FieldStatus, OutcomeStatus
from docuai.draft.precedence import load_precedence
from docuai.facts.observations import Observation
from docuai.projection.project import ProjectionInputs, project

INV, PL, CMR = doc("inv", "commercial_invoice"), doc("pl", "packing_list"), doc("cmr", "cmr")
ROW1, ROW3 = row("inv", 1), row("inv", 3)


def invoice(extractor_version: str = "v1", rows: tuple[int, ...] = (1, 2)) -> list[Observation]:
    v = extractor_version
    found = [obs("inv", "header.invoice_total", "2.000,00", extractor_version=v)]
    for n in rows:
        found += [
            obs("inv", "row.description", f"Valve {n}", row_number=n, extractor_version=v),
            obs("inv", "row.amount", "1.000,00", row_number=n, extractor_version=v),
        ]
    return found


def packing(gross: str) -> list[Observation]:
    return [obs("pl", "header.gross_mass_kg", gross)]


def run(observations: list[Observation], commands: list[Command], docs=(INV, PL)) -> DraftState:  # type: ignore[no-untyped-def]
    return project(
        ProjectionInputs(
            documents=tuple(docs),
            observations=tuple(observations),
            commands=tuple(commands),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )


def rule_ids(state: DraftState) -> set[str]:
    return {f.rule_id for f in state.findings}


EDITS: list[Command] = [
    set_value("c1", "header.gross_mass_kg", "1240", before="1226.00"),
    set_value("c2", f"lines[{ROW1}].origin", "TR", before=None),
    set_value("c3", f"lines[{ROW1}].commodity_code", "8481 80 81 90", before=None),
]


def test_user_commands_survive_reprojection_when_new_observations_arrive() -> None:
    before = run(invoice() + packing("1.226,00"), EDITS)

    # A new CMR arrives, the invoice is re-extracted by a new extractor version
    # (new observation ids, same source rows), and the invoice gains a row.
    new_facts = invoice("v2", rows=(1, 2, 3)) + packing("1.226,00")
    new_facts += [obs("cmr", "header.gross_mass_kg", "1.226,00")]
    after = run(new_facts, EDITS, docs=(INV, PL, CMR))

    for state in (before, after):
        gross = state.draft.header["gross_mass_kg"]
        assert (gross.value, gross.status) == (Decimal(1240), FieldStatus.EDITED)
        line = state.draft.line(ROW1)
        assert line is not None
        assert line.fields["origin"].value == "TR"
        assert line.fields["commodity_code"].value == "8481808190"
        assert all(o.status is OutcomeStatus.APPLIED and not o.stale for o in state.commands)
        assert not rule_ids(state) & {"CMD-01", "CMD-02"}
    assert len(after.draft.lines) == 3
    assert len(after.draft.header["gross_mass_kg"].decision.candidates) == 2


def test_orphaned_command_becomes_cmd01_finding_and_is_kept() -> None:
    edit = set_value("c1", f"lines[{ROW3}].origin", "CN", before=None)
    with_row = run(invoice(rows=(1, 2, 3)) + packing("1.226,00"), [edit])
    assert with_row.draft.line(ROW3) is not None
    assert "CMD-01" not in rule_ids(with_row)

    # Re-extraction no longer finds row 3.
    without_row = run(invoice("v2", rows=(1, 2)) + packing("1.226,00"), [edit])
    assert without_row.draft.line(ROW3) is None
    assert without_row.commands[0].status is OutcomeStatus.ORPHANED
    finding = next(f for f in without_row.findings if f.rule_id == "CMD-01")
    assert finding.finding_id == f"CMD-01:lines[{ROW3}].origin"
    assert finding.params["command_id"] == "c1"


def test_changed_underlying_value_becomes_cmd02_stale_edit() -> None:
    edit = set_value("c1", "header.gross_mass_kg", "1240", before="1226.00")
    assert "CMD-02" not in rule_ids(run(invoice() + packing("1.226,00"), [edit]))

    # The supplier sends a corrected packing list: the document now reads 1230.
    corrected = run(invoice() + packing("1.230,00"), [edit])
    gross = corrected.draft.header["gross_mass_kg"]
    assert gross.value == Decimal(1240)  # the user's value still applies
    finding = next(f for f in corrected.findings if f.rule_id == "CMD-02")
    assert finding.params == {"command_id": "c1", "before": "1226.00", "now": "1230.00"}
    assert finding.finding_id in gross.decision.finding_ids

    # "Use document value" is a Revert of the edit.
    action = finding.actions[0]
    assert action.kind == "Revert"
    revert = Revert(
        command_id="c2", packet_id="pkt-1", actor="usr-1", created_at=T0, target=action.target,
        reverted_command_id=action.payload["reverted_command_id"],
    )  # fmt: skip
    reverted = run(invoice() + packing("1.230,00"), [edit, revert])
    assert reverted.draft.header["gross_mass_kg"].value == Decimal("1230.00")
    assert "CMD-02" not in rule_ids(reverted)


def test_accepting_a_finding_keeps_it_marked() -> None:
    edit = set_value("c1", "header.gross_mass_kg", "1240", before="1226.00")
    accept = AcceptFinding(
        command_id="c2", packet_id="pkt-1", actor="usr-1", created_at=T0,
        target="header.gross_mass_kg", finding_id="CMD-02:header.gross_mass_kg",
    )  # fmt: skip
    state = run(invoice() + packing("1.230,00"), [edit, accept])
    finding = next(f for f in state.findings if f.rule_id == "CMD-02")
    assert finding.accepted
