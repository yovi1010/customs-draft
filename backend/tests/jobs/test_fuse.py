"""Reciprocal rank fusion of word and meaning matches (jobs/hs_knowledge.py)."""

from docuai.hs.knowledge import Passage
from docuai.jobs.hs_knowledge import fuse


def p(reference: str) -> Passage:
    return Passage(
        source="bti", reference=reference, codes=("6806",), language="en", title=reference,
        text="",
    )  # fmt: skip


def test_a_passage_in_both_lists_ranks_first_and_order_is_stable() -> None:
    words = (p("A"), p("B"), p("C"))
    meaning = (p("D"), p("B"), p("E"))
    assert [x.reference for x in fuse((words, meaning), 4)] == ["B", "A", "D", "C"]
    assert fuse((words, meaning), 4) == fuse((words, meaning), 4)
    assert fuse(((), ()), 3) == ()
