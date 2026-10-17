"""Property (M2 exit): no user edit is lost across re-extraction.

Seeded random packets: an invoice is extracted, the user edits values, then the invoice
is re-extracted with rows added, removed or changed. Every edit must then be applied
(the field shows the user's value, with CMD-02 when the document now reads differently)
or reported as orphaned (CMD-01). Seeds make each case reproducible; no new dependency.
"""

import random
from decimal import Decimal

import pytest
from builders import doc, obs, row, set_value

from docuai.checks.catalogue import load_tolerances
from docuai.draft.commands import Command, SetValue
from docuai.draft.model import DraftState, FieldStatus
from docuai.draft.precedence import load_precedence
from docuai.facts.observations import Observation
from docuai.projection.project import ProjectionInputs, project

INV = doc("inv", "commercial_invoice")
COUNTRIES = ("TR", "DE", "BE", "CN")


def extraction(rng: random.Random, version: str) -> tuple[Observation, ...]:
    rows = sorted(rng.sample(range(1, 7), rng.randint(1, 5)))
    found = [
        obs("inv", "header.gross_mass_kg", f"{rng.randint(1000, 9000)}", extractor_version=version)
    ]
    for n in rows:
        found += [
            obs("inv", "row.description", f"Item {n}", row_number=n, extractor_version=version),
            obs(
                "inv",
                "row.amount",
                f"{rng.randint(1, 999)},00",
                row_number=n,
                extractor_version=version,
            ),
            obs(
                "inv", "row.origin", rng.choice(COUNTRIES), row_number=n, extractor_version=version
            ),
        ]
    return tuple(found)


def project_with(observations: tuple[Observation, ...], commands: list[Command]) -> DraftState:
    return project(
        ProjectionInputs(
            documents=(INV,),
            observations=observations,
            commands=tuple(commands),
            precedence=load_precedence(),
            tolerances=load_tolerances(),
        )
    )


def edits(rng: random.Random, state: DraftState) -> list[Command]:
    """Edits on what the user saw, plus some on lines that only exist later or never."""
    commands: list[Command] = []
    for n in range(rng.randint(1, 6)):
        target_row = rng.randint(1, 6)
        line = state.draft.line(row("inv", target_row))
        name = rng.choice(("amount", "origin"))
        seen = line.fields[name].value if line is not None else None
        value = f"{rng.randint(1, 999)}.50" if name == "amount" else rng.choice(COUNTRIES)
        target = f"lines[{row('inv', target_row)}].{name}"
        commands.append(
            set_value(f"c{n}", target, value, before=None if seen is None else str(seen))
        )
    gross = state.draft.header["gross_mass_kg"].value
    commands.append(set_value("cg", "header.gross_mass_kg", "4321", before=str(gross)))
    return commands


@pytest.mark.parametrize("seed", range(200))
def test_every_edit_is_applied_or_reported(seed: int) -> None:
    rng = random.Random(seed)
    first = project_with(extraction(rng, "v1"), [])
    commands = edits(rng, first)
    after = project_with(extraction(rng, "v2"), commands)  # re-extracted: new rows and values

    findings = {(f.rule_id, f.targets[0]) for f in after.findings}
    last_per_target = {c.target: c for c in commands if isinstance(c, SetValue)}
    for target, command in last_per_target.items():
        path = command.path
        line_key = (
            target.removeprefix("lines[").partition("]")[0] if target.startswith("lines[") else None
        )
        if line_key is not None and after.draft.line(line_key) is None:
            assert ("CMD-01", target) in findings, (seed, target)
            continue
        if line_key is not None:
            field = after.draft.line(line_key).fields[target.rpartition(".")[2]]  # type: ignore[union-attr]
        else:
            field = after.draft.header[str(path).removeprefix("header.")]
        expected = (
            Decimal(command.value)
            if target.endswith(("amount", "gross_mass_kg"))
            else command.value
        )
        assert (field.value, field.status) == (expected, FieldStatus.EDITED), (seed, target)
        machine = field.decision.candidates[0].value if field.decision.candidates else None
        if command.before is not None and str(machine) != command.before:
            assert ("CMD-02", target) in findings, (seed, target)
