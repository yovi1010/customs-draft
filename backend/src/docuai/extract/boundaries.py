"""Group a file's pages into documents from per-page cues (ARCHITECTURE.md §8, stage `segment`).

The model perceives each page (type, heading, printed page number, own reference numbers,
issuer, continuation cue); this module decides. For every page after the first, the cues
between it and the page before are weighed (`segment_rules.yaml`) and a sum above the
threshold starts a new document. Documents are therefore contiguous page ranges that cover
every page once. Pure: no I/O besides reading the rules once.
"""

import itertools
from collections import Counter
from collections.abc import Mapping, Sequence
from functools import lru_cache
from importlib.resources import files

import yaml
from pydantic import BaseModel, ConfigDict

from docuai.extract.schemas.segment import PagePerception


class TypeVotes(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    first_page: int
    high: int
    low: int


class SegmentRules(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: int
    boundary_above: int
    cues: Mapping[str, int]
    type_votes: TypeVotes


class GroupedDocument(BaseModel):
    model_config = ConfigDict(frozen=True)

    first_page: int
    last_page: int
    doc_type: str
    certain: bool  # the winning type was seen with high certainty on one of its pages
    start_cues: tuple[str, ...]  # why this document starts here (empty for page 1)


@lru_cache(maxsize=1)
def load_segment_rules() -> SegmentRules:
    text = files(__package__).joinpath("segment_rules.yaml").read_text(encoding="utf-8")
    return SegmentRules.model_validate(yaml.safe_load(text))


def boundary_cues(previous: PagePerception, page: PagePerception) -> list[str]:
    """The cue names that hold between two neighbouring pages (weights live in the rules)."""
    cues = _page_number_cues(previous, page)
    own, before = _references(page), _references(previous)
    if own and before:
        cues.append("shared_reference" if own & before else "different_references")
    if page.doc_type != previous.doc_type:
        cues.append("type_change_with_heading" if page.heading else "type_change_without_heading")
    else:
        cues.append("same_type")
    cues.append("heading" if page.heading else "no_heading")
    if page.continued:
        cues.append("continued")
    issuer, issuer_before = _words(page.issuer), _words(previous.issuer)
    if issuer and issuer_before:
        cues.append("same_issuer" if issuer & issuer_before else "different_issuer")
    return cues


def _page_number_cues(previous: PagePerception, page: PagePerception) -> list[str]:
    cues = []
    number, number_before = page.page_number, previous.page_number
    if number == 1:
        cues.append("printed_first_page")
    elif (
        number is not None
        and number_before is not None
        and number == number_before + 1
        and (page.page_total is None or previous.page_total in (None, page.page_total))
    ):
        cues.append("printed_page_sequence")
    elif number is not None and number > 1:
        cues.append("printed_later_page")
    if number_before is not None and previous.page_total is not None:
        last = number_before >= previous.page_total
        cues.append("previous_printed_last" if last else "previous_printed_not_last")
    return cues


def _references(page: PagePerception) -> set[str]:
    """Own reference numbers compared on letters and digits only ("INV-7/24" == "inv 7 24")."""
    keys = {"".join(ch for ch in ref.upper() if ch.isalnum()) for ref in page.references}
    return {key for key in keys if any(ch.isdigit() for ch in key)}


def _words(name: str | None) -> set[str]:
    """An issuer's distinctive words (three letters or more), to compare two printings."""
    if not name:
        return set()
    cleaned = "".join(ch if ch.isalnum() else " " for ch in name.casefold())
    return {word for word in cleaned.split() if len(word) >= 3}


def group_pages(
    pages: Sequence[PagePerception], rules: SegmentRules | None = None
) -> list[GroupedDocument]:
    """Contiguous documents from page perceptions given in page order (one per page)."""
    rules = rules or load_segment_rules()
    if not pages:
        return []
    groups: list[tuple[list[PagePerception], tuple[str, ...]]] = [([pages[0]], ())]
    for previous, page in itertools.pairwise(pages):
        cues = boundary_cues(previous, page)
        if sum(rules.cues.get(cue, 0) for cue in cues) > rules.boundary_above:
            groups.append(([page], tuple(cues)))
        else:
            groups[-1][0].append(page)
    return [_document(members, cues, rules) for members, cues in groups]


def _document(
    members: list[PagePerception], cues: tuple[str, ...], rules: SegmentRules
) -> GroupedDocument:
    votes: Counter[str] = Counter()
    certain: set[str] = set()
    for index, page in enumerate(members):
        weight = rules.type_votes.high if page.certainty == "high" else rules.type_votes.low
        votes[page.doc_type] += weight + (rules.type_votes.first_page if index == 0 else 0)
        if page.certainty == "high":
            certain.add(page.doc_type)
    best = max(votes.values())
    # A tie goes to the earliest page's type (the first page carries the title).
    doc_type = next(p.doc_type for p in members if votes[p.doc_type] == best)
    return GroupedDocument(
        first_page=members[0].page,
        last_page=members[-1].page,
        doc_type=doc_type,
        certain=doc_type in certain,
        start_cues=cues,
    )
