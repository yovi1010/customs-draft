"""The TARIC nomenclature of one chapter on one date, from the EU's published chapter trees.

The EU TARIC consultation site publishes, per chapter, language and date, the whole goods
nomenclature as a script file that assigns two array literals (``footnotes = [...]`` and
``chaptertree = [...]``). The literals are plain JSON, so they are decoded as data; the
script is never run. A node is an array whose third item is the 10-digit code and whose
fourth is the product-line suffix ("80" for a code line, "10" for a grouping heading such
as "I. PRIMARY FORMS"); its description is the sixth item (HTML: ``<br>``, entities). Its
children are a nested array of nodes; footnotes are a nested array of shorter arrays.
A code line without children is declarable.

Listing a code's children from this tree replaces probing the web service code by code
(reference/completion.py), and it gives each code's text as TARIC shows it on that date.
"""

import json
from collections.abc import Iterator
from typing import TypeGuard

from lxml import html
from pydantic import BaseModel, ConfigDict, JsonValue

from docuai.draft.taric import GoodsCode

CODE_LINE = "80"
_ASSIGNMENT_END = " \t\r\n;"


class NomenclatureFormatError(ValueError):
    """The chapter file isn't the expected script of array literals."""


class NomenclatureLine(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    code: str  # 10 digits
    description: str
    leaf: bool  # no subdivisions


class ChapterTree(BaseModel):
    """The code lines of one chapter on one date, in nomenclature order."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    chapter: str  # 2 digits
    reference_date: str  # ISO date
    lines: tuple[NomenclatureLine, ...]

    def find(self, code: str) -> GoodsCode | None:
        """The 10-digit code as TARIC knows it on the date, or None."""
        for line in self.lines:
            if line.code == code:
                return _goods_code(line)
        return None

    def declarable_under(self, prefix: str) -> tuple[GoodsCode, ...]:
        """Every declarable code whose digits continue ``prefix`` (4, 6, 8 or 10 digits)."""
        return tuple(
            _goods_code(line) for line in self.lines if line.leaf and line.code.startswith(prefix)
        )


def chapter_tree(script: str, chapter: str, reference_date: str) -> ChapterTree:
    """Decode a published chapter file into its code lines."""
    literals = _assignments(script)
    tree = literals.get("chaptertree")
    if not isinstance(tree, list):
        raise NomenclatureFormatError("no chaptertree array in the chapter file")
    lines = tuple(_lines(tree))
    if not lines:
        raise NomenclatureFormatError("the chapter tree has no code lines")
    return ChapterTree(chapter=chapter, reference_date=reference_date, lines=lines)


def _assignments(script: str) -> dict[str, JsonValue]:
    """``name = <JSON literal>;`` statements, decoded one after the other."""
    decoder = json.JSONDecoder(strict=False)  # descriptions contain raw tabs
    found: dict[str, JsonValue] = {}
    position = 0
    while True:
        while position < len(script) and script[position] in _ASSIGNMENT_END:
            position += 1
        if position >= len(script):
            return found
        equals = script.find("=", position)
        if equals < 0:
            raise NomenclatureFormatError("a statement without an assignment")
        name = script[position:equals].strip()
        start = equals + 1
        while start < len(script) and script[start] in " \t":
            start += 1
        try:
            value, position = decoder.raw_decode(script, start)
        except json.JSONDecodeError as error:
            raise NomenclatureFormatError(f"{name}: not a JSON literal") from error
        found[name] = value


def _lines(items: list[JsonValue], groups: tuple[str, ...] = ()) -> Iterator[NomenclatureLine]:
    """Code lines in order. A grouping heading below the CN8 level (a TARIC subdivision
    such as "In the form of granules, for use in certain types of aircraft") prefixes the
    text of the codes under it, so sibling codes that both read "Other" stay apart."""
    for item in items:
        if not _is_node(item):
            continue
        children = list(_child_nodes(item))
        code = str(item[2])
        text = _text(item[5]) if isinstance(item[5], str) else ""
        if item[3] == CODE_LINE:
            described = ": ".join((*groups, text)) if text else ": ".join(groups)
            yield NomenclatureLine(code=code, description=described, leaf=not children)
            yield from _lines(children, groups)
        elif code[8:] != "00" and text:
            yield from _lines(children, (*groups, text))
        else:
            yield from _lines(children, groups)


def _is_node(item: JsonValue) -> TypeGuard[list[JsonValue]]:
    return (
        isinstance(item, list)
        and len(item) > 5
        and isinstance(item[2], str)
        and len(item[2]) == 10
        and item[2].isdigit()
        and isinstance(item[3], str)
    )


def _child_nodes(node: list[JsonValue]) -> Iterator[JsonValue]:
    for part in node:
        if isinstance(part, list):
            yield from (child for child in part if _is_node(child))


def _text(description: str) -> str:
    """TARIC's HTML description as plain text: tags dropped, spaces folded, no trailing ':'."""
    if not description.strip():
        return ""
    fragment = html.fragment_fromstring(description.replace("<br>", " "), create_parent="div")
    return " ".join(fragment.text_content().split()).rstrip(" :")


def _goods_code(line: NomenclatureLine) -> GoodsCode:
    return GoodsCode(code=line.code, description=line.description, declarable=line.leaf)
