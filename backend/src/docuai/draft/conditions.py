"""Projection step 7: the documents TARIC measure conditions require (ARCHITECTURE.md §4.1).

For each line the conditions of its code and origin are read. A condition is a requirement
when TARIC refuses the goods without one of its options (document_codes.yaml). An option is
met when every document it names is in the packet, by the code -> document type mapping;
the documents of the first met option go onto the line's declaration item. A requirement
with no met option is reported by DOC-02, honestly: "one of these", never "missing" when
an option is the declarant's statement (a Y-code) or a condition no document shows.
A supporting document meets a line's condition only when it is for that line
(``line_documents``): a proof of origin states the line's origin and is for its invoice.
"""

from collections.abc import Mapping, Sequence
from importlib.resources import files

import yaml
from pydantic import BaseModel, ConfigDict

from docuai.draft.model import (
    ActiveDocument,
    DeclarationItem,
    DraftField,
    ImportDeclarationDraft,
    SupportingDocument,
)
from docuai.draft.taric import ConditionOption, ConditionSet, DocumentRequirement, ItemDocument


class ConditionRules(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: int
    required_when_otherwise: tuple[str, ...]  # TARIC action codes: no import without it
    statement_types: tuple[str, ...]  # certificate types that are the declarant's statement
    documents: Mapping[str, tuple[str, ...]]  # TARIC document code -> packet document types

    def statement(self, code: str) -> bool:
        return code[:1] in self.statement_types


def load_condition_rules(text: str | None = None) -> ConditionRules:
    source = (
        text
        if text is not None
        else files(__package__).joinpath("document_codes.yaml").read_text(encoding="utf-8")
    )
    return ConditionRules.model_validate(yaml.safe_load(source))


def document_requirements(
    draft: ImportDeclarationDraft,
    documents: Sequence[ActiveDocument],
    condition_sets: Sequence[ConditionSet],
    rules: ConditionRules,
) -> tuple[DocumentRequirement, ...]:
    by_key = {(s.code, s.origin): s for s in condition_sets}
    usable = [d for d in documents if d.usable]
    supporting = {d.document_id: d for d in draft.supporting_documents}
    required = set(rules.required_when_otherwise)
    found: list[DocumentRequirement] = []
    for line in draft.lines:
        code = _digits(line.fields.get("commodity_code"))
        origin = _text(line.fields.get("origin")) or ""
        condition_set = by_key.get((code, origin))
        for condition in condition_set.conditions if condition_set is not None else ():
            if not required & set(condition.otherwise):
                continue
            own = {d.document_id for d in draft.line_documents if d.line_key == line.line_key}
            others = {
                (s.document_id, s.doc_type) for s in supporting.values() if s.document_id not in own
            }
            for_line = [d for d in usable if (d.document_id, d.doc_type) not in others]
            mine = {k: s for k, s in supporting.items() if k in own}
            met = next((m for o in condition.options if (m := _meet(o, for_line, mine, rules))), ())
            alternative = any(
                o.unchecked or any(rules.statement(c) for c in o.documents)
                for o in condition.options
            )
            found.append(
                DocumentRequirement(
                    line_key=line.line_key,
                    condition=condition,
                    met_by=met,
                    alternative=alternative,
                )
            )
    return tuple(found)


def with_item_documents(
    items: Sequence[DeclarationItem], requirements: Sequence[DocumentRequirement]
) -> tuple[DeclarationItem, ...]:
    """Each item carries the documents that meet its lines' conditions, once each."""
    by_line: dict[str, list[ItemDocument]] = {}
    for requirement in requirements:
        by_line.setdefault(requirement.line_key, []).extend(requirement.met_by)
    result = []
    for item in items:
        unique = {
            (d.code, d.document_id): d for key in item.line_keys for d in by_line.get(key, ())
        }
        result.append(item.model_copy(update={"documents": tuple(unique.values())}))
    return tuple(result)


def _meet(
    option: ConditionOption,
    usable: Sequence[ActiveDocument],
    supporting: Mapping[str, SupportingDocument],
    rules: ConditionRules,
) -> tuple[ItemDocument, ...]:
    """The packet documents meeting every code of the option, or () when one is absent.
    A supporting entry counts too: an origin statement printed on an invoice is an origin
    declaration although the document itself is the invoice (draft/supporting.py)."""
    if option.unchecked or not option.documents:
        return ()
    matched = []
    for code in option.documents:
        types = rules.documents.get(code, ())
        document = next((d for d in usable if d.doc_type in types), None)
        if document is not None:
            info = supporting.get(document.document_id)
            document_id, doc_type = document.document_id, document.doc_type
        else:
            info = next((s for s in supporting.values() if s.doc_type in types), None)
            if info is None:
                return ()
            document_id, doc_type = info.document_id, info.doc_type
        matched.append(
            ItemDocument(
                code=code,
                document_id=document_id,
                doc_type=doc_type,
                number=info.number if info is not None else None,
                date=info.date if info is not None else None,
            )
        )
    return tuple(matched)


def _digits(field: DraftField | None) -> str:
    return "".join(ch for ch in str(field.value if field else "") if ch.isdigit())


def _text(field: DraftField | None) -> str | None:
    return field.value if field is not None and isinstance(field.value, str) else None
