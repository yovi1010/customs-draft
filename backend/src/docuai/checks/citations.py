"""CIT-01, NUM-01, READ-01: the draft uses a value whose reading is in doubt (§8.1, §10).

CIT-01: the cited line does not print the value. NUM-01: the printed number reads two ways
("22.000": 22 or 22 000) and none of the document's numbers of its kind settle which.
READ-01: a second look at the page image read another value (draft/slots.py compares).
Extraction keeps such a value with low confidence; these rules put it in the attention
queue, so the user looks at the page instead of scanning for status dots.
"""

from collections.abc import Callable, Iterator

from docuai.checks.catalogue import CheckInput, Rule
from docuai.checks.common import KEEP_AS_IS, actions
from docuai.draft.findings import CommandTemplate, Finding
from docuai.draft.model import Candidate, ChosenBy, DraftField


def value_not_on_cited_line(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    return _doubtful(rule, data, lambda chosen: not chosen.verified)


def number_reads_two_ways(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    return _doubtful(rule, data, lambda chosen: chosen.ambiguous_number)


USE_SECOND_READING = "workspace.action.use_second_reading"


def readings_differ(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    """READ-01: the chosen value, or a document's own value, was read differently twice."""
    for target, name, chosen in _chosen_fields(data):
        if chosen.second_reading is None:
            continue
        second = str(chosen.second_reading)
        yield Finding(
            rule_id=rule.rule_id,
            severity=rule.severity,
            targets=(target,),
            observation_ids=chosen.observation_ids,
            message_key=rule.message_key,
            params={"field": name, "value": _printed(chosen), "second": second},
            actions=(
                CommandTemplate(
                    kind="SetValue",
                    target=target,
                    payload={"value": second},
                    label_key=USE_SECOND_READING,
                ),
                *actions(target),
            ),
        )
    usable = {d.document_id for d in data.documents if d.usable}
    for reading in data.second_readings:
        if reading.document_id not in usable:
            continue
        target = f"documents[{reading.document_id}].{reading.field}"
        yield Finding(
            rule_id=rule.rule_id,
            severity=rule.severity,
            targets=(target,),
            observation_ids=reading.observation_ids,
            message_key=rule.message_key,
            params={"field": reading.field, "value": reading.first, "second": reading.second},
            actions=(CommandTemplate(kind="AcceptFinding", target=target, label_key=KEEP_AS_IS),),
        )


def _chosen_fields(data: CheckInput) -> Iterator[tuple[str, str, Candidate]]:
    """Each draft field whose value precedence chose, with its target and winning candidate."""
    fields = [(f"header.{name}", name, field) for name, field in data.draft.header.items()]
    for line in data.draft.lines:
        fields += [
            (f"lines[{line.line_key}].{name}", name, field) for name, field in line.fields.items()
        ]
    for target, name, field in fields:
        chosen = _chosen(field)
        if chosen is not None:
            yield target, name, chosen


def _printed(chosen: Candidate) -> str:
    return chosen.evidence.printed if chosen.evidence else str(chosen.value)


def _doubtful(
    rule: Rule, data: CheckInput, in_doubt: Callable[[Candidate], bool]
) -> Iterator[Finding]:
    for target, name, chosen in _chosen_fields(data):
        if not in_doubt(chosen):
            continue
        yield Finding(
            rule_id=rule.rule_id,
            severity=rule.severity,
            targets=(target,),
            observation_ids=chosen.observation_ids,
            message_key=rule.message_key,
            params={"field": name, "value": _printed(chosen)},
            actions=actions(target),
        )


def _chosen(field: DraftField) -> Candidate | None:
    """The winning candidate when precedence chose it (not the user or company memory)."""
    candidates = field.decision.candidates
    if field.decision.chosen_by is not ChosenBy.RULE or not candidates:
        return None
    return candidates[0]
