"""Which supporting documents apply to which goods line; origin statements on invoices.

A proof of preferential origin (EUR.1, EUR-MED, origin declaration) counts for a line only
when the origin it states is the line's origin. A document that names invoices (an EUR.1's
invoice reference) or is printed on one (an invoice declaration) covers those invoices'
lines only; one that names no invoice of the packet covers every line. The duty estimate,
ORG-02 and the TARIC conditions read the result (``line_documents``), never the packet.

An origin text on an invoice is an invoice declaration only when its wording is one
(origin_proofs.yaml). The phrases are compared word by word on the value the model read;
nothing here searches the document.
"""

import unicodedata
from collections.abc import Iterable, Sequence
from importlib.resources import files

import yaml
from pydantic import BaseModel, ConfigDict

from docuai.draft.model import (
    DraftField,
    GoodsLine,
    LineDocument,
    OriginStatement,
    SupportingDocument,
)
from docuai.facts.observations import Observation


class OriginProofRules(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: int
    preferential_origin: tuple[str, ...]  # proof types that must state the line's origin
    invoice_declaration: tuple[str, ...]  # phrases of an invoice declaration


def load_origin_proof_rules(text: str | None = None) -> OriginProofRules:
    source = (
        text
        if text is not None
        else files(__package__).joinpath("origin_proofs.yaml").read_text(encoding="utf-8")
    )
    return OriginProofRules.model_validate(yaml.safe_load(source))


def words(text: str) -> tuple[str, ...]:
    """Lower-case words without accents or punctuation: 'L'exportateur agréé' ->
    ('l', 'exportateur', 'agree')."""
    found: list[str] = []
    current: list[str] = []
    for char in unicodedata.normalize("NFKD", text).casefold():
        if unicodedata.combining(char):
            continue
        if char.isalnum():
            current.append(char)
        elif current:
            found.append("".join(current))
            current = []
    if current:
        found.append("".join(current))
    return tuple(found)


def is_invoice_declaration(text: str, rules: OriginProofRules) -> bool:
    said = words(text)
    for phrase in rules.invoice_declaration:
        wanted = words(phrase)
        size = len(wanted)
        if size and any(said[i : i + size] == wanted for i in range(len(said) - size + 1)):
            return True
    return False


def origin_statements(
    observations: Iterable[Observation], rules: OriginProofRules
) -> tuple[OriginStatement, ...]:
    """The first non-blank origin text of each document, and whether it is a declaration."""
    found: dict[str, OriginStatement] = {}
    for observation in observations:
        text = observation.raw_value.strip()
        document_id = observation.source.document_id
        if observation.field_key != "document.origin_statement" or not text:
            continue
        found.setdefault(
            document_id,
            OriginStatement(
                document_id=document_id,
                text=text,
                observation_ids=(observation.observation_id,),
                declaration=is_invoice_declaration(text, rules),
            ),
        )
    return tuple(found.values())


def line_documents(
    lines: Sequence[GoodsLine],
    supporting: Sequence[SupportingDocument],
    rules: OriginProofRules,
) -> tuple[LineDocument, ...]:
    found = []
    for line in lines:
        origin = _text(line.fields.get("origin"))
        for document in supporting:
            if document.invoices and line.source_document_id not in document.invoices:
                continue
            if document.doc_type in rules.preferential_origin and origin not in document.origins:
                continue
            found.append(
                LineDocument(
                    line_key=line.line_key,
                    document_id=document.document_id,
                    doc_type=document.doc_type,
                )
            )
    return tuple(found)


def _text(field: DraftField | None) -> str | None:
    return field.value if field is not None and isinstance(field.value, str) else None
