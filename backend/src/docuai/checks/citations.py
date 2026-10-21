"""CIT-01: the draft uses a value its cited line does not print (ARCHITECTURE.md §10).

The citation check keeps such a value with low confidence; this rule puts it in the
attention queue, so the user looks at the page instead of scanning for status dots.
"""

from collections.abc import Iterator

from docuai.checks.catalogue import CheckInput, Rule
from docuai.checks.common import actions
from docuai.draft.findings import Finding
from docuai.draft.model import Candidate, ChosenBy, DraftField


def value_not_on_cited_line(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    fields = [(f"header.{name}", name, field) for name, field in data.draft.header.items()]
    for line in data.draft.lines:
        fields += [
            (f"lines[{line.line_key}].{name}", name, field) for name, field in line.fields.items()
        ]
    for target, name, field in fields:
        chosen = _chosen(field)
        if chosen is None:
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
    """The winning candidate when precedence chose it and its line does not print it."""
    candidates = field.decision.candidates
    if field.decision.chosen_by is not ChosenBy.RULE or not candidates:
        return None
    return None if candidates[0].verified else candidates[0]
