"""Automatic error attribution: where a value the user corrected went wrong (§10.2).

Pure and deterministic, from data already stored: the projected draft (each edited
field keeps the machine's candidates and rule), the observations with their cited
layout lines, and the pages' text. No model call, and no regex on document text: the
corrected value is looked for by normalising the line's words with the same code the
projection uses (``normalize_value``) and comparing the results. The first row that
matches wins.

| category       | signal                                                            |
|----------------|-------------------------------------------------------------------|
| precedence     | a document gave the corrected value, the draft chose another; or a |
|                | rule (sum, template default) made the machine value                |
| extraction     | the corrected value is in the cited lines (misread, wrong part)    |
| hallucination  | the chosen observation's cited lines don't contain its value       |
| extraction     | the corrected value is in nearby or other lines, but no            |
|                | observation carries it (wrong line, or missed)                     |
| suggestion     | the machine value was an HS suggestion, and the code is in no text |
| possibly_ocr   | the value is in no text, but a document on an OCR page gave the    |
|                | field: a second read of the page would tell                        |
| missing_data   | the value is in no document; not an error of the pipeline          |
"""

from collections.abc import Iterable, Mapping, Sequence
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from docuai.core.numbers import DecimalSeparator
from docuai.core.text import compact, fold
from docuai.draft.documents import DocumentInfo
from docuai.draft.field_keys import FieldSpec, ValueKind, header_spec, line_spec
from docuai.draft.model import Candidate, CommandOutcome, DraftField, DraftState, FieldValue
from docuai.draft.slots import normalize_value
from docuai.facts.layout import LayoutLine, Page
from docuai.facts.observations import Observation

NEARBY = 3  # lines above and below a cited line on the same page
_WINDOW = 3  # words joined when looking for a value ("1 226,00", "United Kingdom")
_MIN_SPECIFIC = 3  # digits (or characters) a value needs before we look for it anywhere
_CORRECTIONS = frozenset({"SetValue", "ChooseCandidate"})


class ErrorCategory(StrEnum):
    PRECEDENCE = "precedence"
    HALLUCINATION = "hallucination"
    EXTRACTION = "extraction"
    SUGGESTION = "suggestion"
    POSSIBLY_OCR = "possibly_ocr"
    MISSING_DATA = "missing_data"


class FoundIn(StrEnum):
    CANDIDATE = "candidate"  # an observation carries the corrected value
    CITED = "cited"
    NEARBY = "nearby"
    ELSEWHERE = "elsewhere"
    NOWHERE = "nowhere"


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Attribution(_Frozen):
    command_id: str
    target: str
    field: str
    category: ErrorCategory
    found_in: FoundIn
    machine_value: str | None
    corrected_value: str
    extractor_version: str | None  # of the observation behind the machine value
    rule: str | None  # what made the machine value (precedence:…, derived:…, suggestion:…)
    line_ids: tuple[str, ...] = ()  # lines that hold the corrected value


class AttributionInputs(_Frozen):
    state: DraftState
    observations: tuple[Observation, ...]
    documents: tuple[DocumentInfo, ...]
    pages: tuple[Page, ...]


class _Text:
    """The packet's layout lines, indexed for the cited / nearby / elsewhere search."""

    def __init__(self, pages: Iterable[Page]) -> None:
        self.by_id: dict[str, LayoutLine] = {}
        self.position: dict[str, tuple[str, int]] = {}
        self.page_lines: dict[str, tuple[LayoutLine, ...]] = {}
        self.ocr_pages = set[str]()
        for page in pages:
            self.page_lines[page.page_id] = page.lines
            if page.text_source == "ocr":
                self.ocr_pages.add(page.page_id)
            for index, line in enumerate(page.lines):
                self.by_id[line.line_id] = line
                self.position[line.line_id] = (page.page_id, index)

    def nearby(self, cited: Iterable[str]) -> tuple[LayoutLine, ...]:
        found: dict[str, LayoutLine] = {}
        for line_id in cited:
            if line_id not in self.position:
                continue
            page_id, index = self.position[line_id]
            lines = self.page_lines[page_id]
            for near in lines[max(index - NEARBY, 0) : index + NEARBY + 1]:
                found.setdefault(near.line_id, near)
        return tuple(found.values())


def attribute(inputs: AttributionInputs) -> tuple[Attribution, ...]:
    """One attribution per field whose effective user command changed the machine value."""
    outcomes = {o.command_id: o for o in inputs.state.commands}
    observations = {o.observation_id: o for o in inputs.observations}
    separators = {d.document_id: d.decimal_separator for d in inputs.documents}
    text = _Text(inputs.pages)
    edited: list[tuple[str, FieldSpec, DraftField, str | None]] = []
    for name, field in inputs.state.draft.header.items():
        if (spec := header_spec(name)) is not None:
            edited.append((f"header.{name}", spec, field, None))
    for line in inputs.state.draft.lines:
        for name, field in line.fields.items():
            if (spec := line_spec(name)) is not None:
                edited.append((f"lines[{line.line_key}].{name}", spec, field, line.line_key))
    found: list[Attribution] = []
    for target, spec, field, line_key in edited:
        outcome = outcomes.get(field.decision.command_id or "")
        if outcome is None or outcome.kind not in _CORRECTIONS or field.value is None:
            continue
        if outcome.machine_value is not None and outcome.machine_value == field.value:
            continue  # the user confirmed the machine value
        fallback = _row_version(inputs.observations, line_key)
        found.append(
            _attribute(target, spec, field, outcome, observations, separators, text, fallback)
        )
    return tuple(found)


def _attribute(
    target: str,
    spec: FieldSpec,
    field: DraftField,
    outcome: CommandOutcome,
    observations: Mapping[str, Observation],
    separators: Mapping[str, DecimalSeparator | None],
    text: _Text,
    fallback_version: str | None,
) -> Attribution:
    corrected, machine = field.value, outcome.machine_value
    assert corrected is not None
    candidates = field.decision.candidates
    chosen = [c for c in candidates if machine is not None and c.value == machine]
    cited_obs = [
        observations[i] for c in candidates for i in c.observation_ids if i in observations
    ]
    chosen_obs = [observations[i] for c in chosen for i in c.observation_ids if i in observations]
    version = next((o.extractor_version for o in (*chosen_obs, *cited_obs)), fallback_version)
    rule = field.decision.rule

    def result(category: ErrorCategory, where: FoundIn, lines: Sequence[str] = ()) -> Attribution:
        return Attribution(
            command_id=outcome.command_id, target=target, field=spec.name, category=category,
            found_in=where, machine_value=_text(machine), corrected_value=_text(corrected) or "",
            extractor_version=version, rule=rule, line_ids=tuple(lines),
        )  # fmt: skip

    holding = [c for c in candidates if c.value == corrected]
    if holding:
        return result(ErrorCategory.PRECEDENCE, FoundIn.CANDIDATE, _lines_of(holding, observations))
    separator = next((separators.get(o.source.document_id) for o in cited_obs), None)
    where, hits = _search(spec.kind, corrected, cited_obs, text, separator)
    if where is FoundIn.CITED:
        return result(ErrorCategory.EXTRACTION, where, hits)  # misread, or the wrong part
    if machine is not None and any(
        _hallucinated(spec.kind, o, machine, text, separators) for o in chosen_obs
    ):
        return result(ErrorCategory.HALLUCINATION, where, hits)
    if where is not FoundIn.NOWHERE:
        return result(ErrorCategory.EXTRACTION, where, hits)
    if rule is not None and rule.startswith("suggestion:"):
        return result(ErrorCategory.SUGGESTION, FoundIn.NOWHERE)
    if machine is not None and not chosen:
        return result(ErrorCategory.PRECEDENCE, FoundIn.NOWHERE)  # a rule made the value
    if any(o.source.page_id in text.ocr_pages for o in cited_obs):
        return result(ErrorCategory.POSSIBLY_OCR, FoundIn.NOWHERE)
    return result(ErrorCategory.MISSING_DATA, FoundIn.NOWHERE)


def _search(
    kind: ValueKind,
    value: FieldValue,
    cited_obs: Sequence[Observation],
    text: _Text,
    separator: DecimalSeparator | None,
) -> tuple[FoundIn, list[str]]:
    """The first of cited, nearby, elsewhere whose lines hold the value."""
    cited_ids = [line_id for o in cited_obs for line_id in o.source.line_ids]
    cited = [text.by_id[i] for i in cited_ids if i in text.by_id]
    nearby = [line for line in text.nearby(cited_ids) if line.line_id not in cited_ids]
    elsewhere = list(text.by_id.values()) if _specific(kind, value) else []
    for where, lines in (
        (FoundIn.CITED, cited), (FoundIn.NEARBY, nearby), (FoundIn.ELSEWHERE, elsewhere)
    ):  # fmt: skip
        if hits := _holding(kind, value, lines, separator):
            return where, hits
    return FoundIn.NOWHERE, []


def _hallucinated(
    kind: ValueKind,
    observation: Observation,
    machine: FieldValue,
    text: _Text,
    separators: Mapping[str, DecimalSeparator | None],
) -> bool:
    """The citation names lines we have, and none of them holds the extracted value."""
    if observation.derivation is not None:
        return False  # computed by code from other observations, not read from a line
    lines = [text.by_id[i] for i in observation.source.line_ids if i in text.by_id]
    if not lines:
        return False  # no stored text to check against
    if any(observation.raw_value.strip() and observation.raw_value in line.text for line in lines):
        return False
    separator = separators.get(observation.source.document_id)
    return not _holding(kind, machine, lines, separator)


def _holding(
    kind: ValueKind, value: FieldValue, lines: Sequence[LayoutLine], sep: DecimalSeparator | None
) -> list[str]:
    hits = [line.line_id for line in lines if _contains(kind, value, line.text, sep)]
    if not hits and len(lines) > 1 and _contains(kind, value, _joined(lines), sep):
        hits = [line.line_id for line in lines]  # a description over several lines
    return hits


def _joined(lines: Sequence[LayoutLine]) -> str:
    return " ".join(line.text for line in lines)


def _contains(kind: ValueKind, value: FieldValue, text: str, sep: DecimalSeparator | None) -> bool:
    if kind in (ValueKind.TEXT, ValueKind.PLACE):
        wanted = fold(str(value))
        return bool(wanted) and wanted in fold(text)
    if kind is ValueKind.CODE:
        wanted = compact(str(value))
        return bool(wanted) and wanted in compact(text)
    words = text.split()
    for start in range(len(words)):
        for size in range(1, _WINDOW + 1):
            window = words[start : start + size]
            if len(window) < size:
                break
            if kind.is_numeric:
                if size > 1 and not _is_digit_group(window[-1]):
                    break  # "1 226,00": later words must be groups of three digits
                token = _number_token("".join(window))
            else:
                token = " ".join(window)
            if token and normalize_value(kind, token, sep) == value:
                return True
    return False


def _is_digit_group(word: str) -> bool:
    return len(word) >= 3 and word[:3].isdigit() and (len(word) == 3 or not word[3].isdigit())


def _number_token(word: str) -> str:
    """The number inside a word: "1.226,00kg" -> "1.226,00", "(12)" stays for negatives."""
    digits = [i for i, char in enumerate(word) if char.isdigit()]
    if not digits:
        return ""
    start, end = digits[0], digits[-1] + 1
    if start > 0 and word[start - 1] in "-(":
        start -= 1
    if word[start] == "(" and end < len(word) and word[end] == ")":
        end += 1
    return word[start:end]


def _specific(kind: ValueKind, value: FieldValue) -> bool:
    """Worth looking for anywhere in the packet: "12" or "IM" is printed on every page."""
    if isinstance(value, Decimal):
        return sum(char.isdigit() for char in format(value.normalize(), "f")) >= _MIN_SPECIFIC
    if kind in (ValueKind.TEXT, ValueKind.PLACE, ValueKind.CODE):
        return len(compact(value)) > _MIN_SPECIFIC
    return True  # matched word by word through its normaliser (countries, currencies …)


def _lines_of(
    candidates: Iterable[Candidate], observations: Mapping[str, Observation]
) -> list[str]:
    return [
        line_id
        for c in candidates
        for i in c.observation_ids
        if i in observations
        for line_id in observations[i].source.line_ids
    ]


def _row_version(observations: Iterable[Observation], line_key: str | None) -> str | None:
    if line_key is None:
        return None
    return next((o.extractor_version for o in observations if o.row_id == line_key), None)


def _text(value: FieldValue | None) -> str | None:
    return None if value is None else format(value, "f") if isinstance(value, Decimal) else value
