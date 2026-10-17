"""The declaration template: defaults for fields no document states (ARCHITECTURE.md §2).

Applied to the machine draft after precedence: a field with a document value keeps it,
and a user command still overrides a default. Loaded outside project(), like the
precedence table.
"""

from collections.abc import Mapping
from importlib.resources import files

import yaml
from pydantic import BaseModel, ConfigDict, field_validator

from docuai.draft.field_keys import header_spec
from docuai.draft.model import (
    ChosenBy,
    DraftField,
    FieldDecision,
    FieldStatus,
    ImportDeclarationDraft,
)
from docuai.draft.slots import normalize_value


class DeclarationTemplate(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = "none"
    header: Mapping[str, str] = {}

    @field_validator("header")
    @classmethod
    def _registered(cls, header: Mapping[str, str]) -> Mapping[str, str]:
        unknown = sorted(name for name in header if header_spec(name) is None)
        if unknown:
            raise ValueError(f"template names unregistered header fields: {unknown}")
        return header


def load_template(text: str | None = None) -> DeclarationTemplate:
    source = (
        text
        if text is not None
        else files(__package__).joinpath("template.yaml").read_text(encoding="utf-8")
    )
    return DeclarationTemplate.model_validate(yaml.safe_load(source))


def apply_template(
    draft: ImportDeclarationDraft, template: DeclarationTemplate
) -> ImportDeclarationDraft:
    header = dict(draft.header)
    for name, default in template.header.items():
        spec = header_spec(name)
        current = header.get(name)
        if spec is None or (current is not None and current.value is not None):
            continue
        header[name] = DraftField(
            value=normalize_value(spec.kind, default, "."),
            status=FieldStatus.AUTO,
            decision=FieldDecision(chosen_by=ChosenBy.DEFAULT, rule=f"template:{template.name}"),
        )
    return draft.model_copy(update={"header": header})
