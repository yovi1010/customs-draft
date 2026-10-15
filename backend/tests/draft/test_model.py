from datetime import UTC, datetime

import pytest
from pydantic import TypeAdapter, ValidationError

from docuai.draft.commands import Command, SetValue
from docuai.draft.field_keys import (
    HEADER_FIELDS,
    LINE_FIELDS,
    is_registered,
    spec_for_observation_key,
)
from docuai.draft.findings import CommandTemplate, Finding, Severity
from docuai.draft.paths import DocumentPath, HeaderPath, LinePath, parse_target

COMMANDS: TypeAdapter[Command] = TypeAdapter(Command)
NOW = datetime(2026, 10, 15, tzinfo=UTC)


def test_registry_names_are_unique_per_scope() -> None:
    assert len({f.name for f in HEADER_FIELDS}) == len(HEADER_FIELDS)
    assert len({f.name for f in LINE_FIELDS}) == len(LINE_FIELDS)


def test_observation_keys_resolve_to_specs() -> None:
    spec = spec_for_observation_key("row.net_mass_kg")
    assert spec is not None
    assert spec.kind.is_numeric
    assert is_registered("header.gross_mass_kg")
    assert not is_registered("header.supplier_brand")


def test_eucdm_fixes_from_porting_are_applied() -> None:
    by_name = {f.name: f for f in (*HEADER_FIELDS, *LINE_FIELDS)}
    assert by_name["declaration_type"].eucdm == "11 01 000 000"
    assert by_name["commodity_code"].eucdm == "18 09 058 000"


@pytest.mark.parametrize(
    ("target", "expected"),
    [
        ("header.gross_mass_kg", HeaderPath(field="gross_mass_kg")),
        (
            "lines[source-row-abc].commodity_code",
            LinePath(line_key="source-row-abc", field="commodity_code"),
        ),
        ("lines[manual-1]", LinePath(line_key="manual-1")),
        ("documents[doc-1].type", DocumentPath(document_id="doc-1", attribute="type")),
        ("documents[doc-1]", DocumentPath(document_id="doc-1")),
    ],
)
def test_targets_parse_and_round_trip(target: str, expected: object) -> None:
    path = parse_target(target)
    assert path == expected
    assert str(path) == target


@pytest.mark.parametrize(
    "target",
    ["header.nope", "lines[k].nope", "lines[]", "lines[k]x", "documents[d].owner", "other"],
)
def test_bad_targets_are_rejected(target: str) -> None:
    with pytest.raises(ValueError, match=r"unknown|malformed"):
        parse_target(target)


def test_commands_parse_by_kind() -> None:
    command = COMMANDS.validate_python(
        {
            "kind": "SetValue",
            "command_id": "cmd-1",
            "packet_id": "pkt-1",
            "actor": "usr-7",
            "created_at": NOW,
            "target": "header.gross_mass_kg",
            "before": "1226",
            "value": "1262",
        }
    )
    assert isinstance(command, SetValue)
    assert command.path == HeaderPath(field="gross_mass_kg")
    assert not command.is_system


@pytest.mark.parametrize("actor", ["reviewer", "system", "system:", "usr-"])
def test_actors_must_be_users_or_system(actor: str) -> None:
    with pytest.raises(ValidationError):
        SetValue(
            command_id="c",
            packet_id="p",
            actor=actor,
            created_at=NOW,
            target="header.incoterm",
            value="FCA",
        )


def test_system_actor_is_explicit() -> None:
    command = SetValue(
        command_id="c",
        packet_id="p",
        actor="system:autofill",
        created_at=NOW,
        target="header.incoterm",
        value="FCA",
    )
    assert command.is_system


def test_finding_id_is_deterministic() -> None:
    finding = Finding(
        rule_id="MASS-02",
        severity=Severity.CHECK,
        targets=("header.gross_mass_kg",),
        message_key="finding.MASS-02",
    )
    assert finding.finding_id == "MASS-02:header.gross_mass_kg"


def test_finding_has_at_most_three_actions() -> None:
    action = CommandTemplate(
        kind="AcceptFinding", target="header.incoterm", label_key="action.keep"
    )
    with pytest.raises(ValidationError):
        Finding(
            rule_id="X-01",
            severity=Severity.INFO,
            targets=("header.incoterm",),
            message_key="finding.X-01",
            actions=(action,) * 4,
        )
