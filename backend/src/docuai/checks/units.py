"""MASS-04: a mass printed in a unit nobody could read (ARCHITECTURE.md §10).

Extraction never turns such a mass into kilograms ("1,226 Ztr" is not 1.226 kg); the
field stays empty or takes another document's value. This rule shows what was printed
on the field it would have filled, so the user opens the page and enters the weight.
"""

from collections.abc import Iterator

from docuai.checks.catalogue import CheckInput, Rule
from docuai.checks.common import KEEP_AS_IS, actions
from docuai.draft.findings import CommandTemplate, Finding
from docuai.draft.model import UnreadValue


def mass_unit_unread(rule: Rule, data: CheckInput) -> Iterator[Finding]:
    line_of: dict[str, str] = {}
    for line in data.draft.lines:
        line_of[line.line_key] = line.line_key
        for matched in line.matched_rows:
            line_of.setdefault(matched.row_id, line.line_key)
    by_target: dict[str, list[UnreadValue]] = {}
    for value in data.unread_values:
        by_target.setdefault(_target(value, line_of), []).append(value)
    for target, values in by_target.items():
        yield Finding(
            rule_id=rule.rule_id,
            severity=rule.severity,
            targets=(target,),
            observation_ids=tuple(v.observation_id for v in values),
            message_key=rule.message_key,
            params={"printed": "; ".join(dict.fromkeys(v.printed for v in values))},
            actions=(
                (CommandTemplate(kind="AcceptFinding", target=target, label_key=KEEP_AS_IS),)
                if target.startswith("documents[")
                else actions(target)
            ),
        )


def _target(value: UnreadValue, line_of: dict[str, str]) -> str:
    """The field it would have filled; its document when no goods line took its row."""
    if value.row_id is None:
        return f"header.{value.field}"
    line_key = line_of.get(value.row_id)
    if line_key is None:
        return f"documents[{value.document_id}]"
    return f"lines[{line_key}].{value.field}"
