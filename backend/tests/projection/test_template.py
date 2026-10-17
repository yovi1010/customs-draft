"""Template defaults fill only what no document and no user gives."""

import pytest
from builders import doc, obs, set_value
from pydantic import ValidationError

from docuai.checks.catalogue import load_tolerances
from docuai.draft.commands import Command
from docuai.draft.model import ChosenBy, DraftState, FieldStatus
from docuai.draft.precedence import load_precedence
from docuai.draft.template import DeclarationTemplate, load_template
from docuai.facts.observations import Observation
from docuai.projection.project import ProjectionInputs, project

INV = doc("inv", "commercial_invoice")


def run(
    observations: tuple[Observation, ...] = (), commands: tuple[Command, ...] = ()
) -> DraftState:
    return project(
        ProjectionInputs(
            documents=(INV,),
            observations=observations,
            commands=commands,
            precedence=load_precedence(),
            tolerances=load_tolerances(),
            template=load_template(),
        )
    )


def test_the_default_template_fills_the_declaration_type() -> None:
    field = run().draft.header["declaration_type"]
    assert (field.value, field.status) == ("IM", FieldStatus.AUTO)
    assert field.decision.chosen_by is ChosenBy.DEFAULT
    assert run().draft.header["additional_declaration_type"].value == "A"


def test_a_document_value_beats_the_template() -> None:
    field = run((obs("inv", "header.declaration_type", "ex"),)).draft.header["declaration_type"]
    assert (field.value, field.decision.chosen_by) == ("EX", ChosenBy.RULE)


def test_a_user_command_beats_the_template() -> None:
    command = set_value("c1", "header.declaration_type", "CO", before="IM")
    field = run(commands=(command,)).draft.header["declaration_type"]
    assert (field.value, field.status) == ("CO", FieldStatus.EDITED)


def test_a_template_may_only_name_registered_fields() -> None:
    with pytest.raises(ValidationError, match="unregistered"):
        DeclarationTemplate(name="x", header={"not_a_field": "1"})
