"""CIT-01 and NUM-01: the draft uses a value whose reading is in doubt (ARCHITECTURE.md §10).

CIT-01: the cited line does not print the value. NUM-01: the printed number reads two ways
("22.000": 22 or 22 000) and none of the document's numbers of its kind settle which.
Extraction keeps such a value with low confidence; these rules put it in the attention
queue, so the user looks at the page instead of scanning for status dots.
"""

from collections.abc import Callable, Iterator

from docuai.checks.catalogue import CheckInput, Rule
from docuai.checks.common import actions
from docuai.draft.findings import Finding
from docuai.draft.model import Candidate, ChosenBy, DraftField


def value_not_on_cited_line(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    return _doubtful(rule, data, lambda chosen: not chosen.verified)


def number_reads_two_ways(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    return _doubtful(rule, data, lambda chosen: chosen.ambiguous_number)


def _doubtful(
    rule: Rule, data: CheckInput, in_doubt: Callable[[Candidate], bool]
) -> Iterator[Finding]:
    fields = [(f"header.{name}", name, field) for name, field in data.draft.header.items()]
    for line in data.draft.lines:
        fields += [
            (f"lines[{line.line_key}].{name}", name, field) for name, field in line.fields.items()
        ]
    for target, name, field in fields:
        chosen = _chosen(field)
        if chosen is None or not in_doubt(chosen):
            continue
        yield Finding(
            rule_id=rule.rule_id,
            severity=rule.severity,
            targets=(target,),
            observation_ids=chosen.observation_ids,
            message_key=rule.message_key,
            params={
                "field": name,
                "value": chosen.evidence.printed if chosen.evidence else str(chosen.value),
            },
            actions=actions(target),
        )


def _chosen(field: DraftField) -> Candidate | None:
    """The winning candidate when precedence chose it (not the user or company memory)."""
    candidates = field.decision.candidates
    if field.decision.chosen_by is not ChosenBy.RULE or not candidates:
        return None
    return candidates[0]
