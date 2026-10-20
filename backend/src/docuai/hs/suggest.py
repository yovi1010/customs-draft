"""HS suggestions for a goods line (ARCHITECTURE.md §10.1): a fixed workflow, two model calls.

1. Search: rulings and notes for the description (no model).
2. Candidates: the model names up to 3 subheadings or CN codes, citing passages.
3. Expand: for each candidate, the declarable TARIC codes under it and every note that
   applies to it (no model). A candidate with no declarable code on the date (a code from
   an older CN, or one that never existed) is widened up the hierarchy (8 -> 6 -> 4
   digits) to the first level that has some, and the list says so; a 10-digit candidate
   is read as its CN code.
4. Choose: the model ranks up to 3 of those declarable codes, citing passages.
A line whose printed code has several declarable completions (HS-02) skips steps 1-2:
the printed code is the only candidate, so the model only ranks its completions.
Code then keeps only codes TARIC offered and citations to passages that were shown, and
counts the retrieved rulings under each code's subheading as its support. Prompts never
name past packets or suppliers; the model never computes.
"""

from collections.abc import Sequence
from datetime import date
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from docuai.core.ids import stable_sha256
from docuai.draft.hs import HsSuggestion, SuggestedCode
from docuai.draft.taric import GoodsCode
from docuai.hs.knowledge import KnowledgeSearch, KnowledgeSource, Passage
from docuai.llm.client import CallTrace, LlmClient
from docuai.llm.interface import GenerationParams, TextPart
from docuai.llm.prompts import load_prompt
from docuai.llm.schema import schema_hash, strict_schema

CANDIDATES_PROMPT = "hs_candidates.v1"
CHOOSE_PROMPT = "hs_choose.v1"
PARAMS = GenerationParams(max_output_tokens=4000)
RULINGS = 8
NOTES = 6
PASSAGE_CHARS = 1500  # a long explanatory note is cut; its reference stays citable
CANDIDATE_DIGITS = (6, 8, 10)
WIDER_DIGITS = (6, 4)
MAX_CODES = 3
MAX_OFFERED = 30  # declarable codes shown for one line (a widened heading can have many)
NOTE_SOURCES: tuple[KnowledgeSource, ...] = ("legal_note", "cn_note", "wco_note")


class GoodsToClassify(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    line_key: str
    description: str
    origin: str | None = None
    printed: str | None = None  # a printed 6/8-digit code with several completions (HS-02)


class DeclarableCodes(Protocol):
    async def under(self, code: str, on: date) -> tuple[GoodsCode, ...]:
        """The declarable 10-digit codes under a 4-, 6- or 8-digit code on that date."""
        ...


class _Candidate(BaseModel):
    code: str = Field(description="6 or 8 digits")
    reasoning: str
    sources: list[str] = Field(description="passage ids, e.g. P3")


class HsCandidates(BaseModel):
    candidates: list[_Candidate]


class _Choice(BaseModel):
    code: str = Field(description="10 digits, copied from the list")
    reasoning: str
    sources: list[str] = Field(description="passage ids, e.g. P3")


class HsChoice(BaseModel):
    ranked: list[_Choice]


def suggester_version(model: str) -> str:
    config = stable_sha256(
        {
            "candidates": load_prompt(CANDIDATES_PROMPT).sha256,
            "choose": load_prompt(CHOOSE_PROMPT).sha256,
            "schemas": [
                schema_hash(strict_schema(HsCandidates)),
                schema_hash(strict_schema(HsChoice)),
            ],
            "model": model,
            "budgets": [RULINGS, NOTES, PASSAGE_CHARS, MAX_OFFERED],
        }
    )
    return f"hs_suggest.v2:{config[:12]}"


async def suggest_codes(
    goods: GoodsToClassify,
    *,
    knowledge: KnowledgeSearch,
    declarable: DeclarableCodes,
    client: LlmClient,
    model: str,
    on: date,
) -> tuple[HsSuggestion, tuple[CallTrace, ...]]:
    rulings = await knowledge.search(goods.description, sources=("bti",), limit=RULINGS)
    traces: list[CallTrace] = []
    if goods.printed is not None:
        candidates = [goods.printed]
    else:
        notes = await knowledge.search(goods.description, sources=NOTE_SOURCES, limit=NOTES)
        first = _numbered([*notes, *rulings])
        found, trace1 = await client.structured(
            model=model,
            system=load_prompt(CANDIDATES_PROMPT).text,
            user=(TextPart(text=_goods(goods) + _passages(first)),),
            response_model=HsCandidates,
            params=PARAMS,
        )
        traces.append(trace1)
        candidates = [c.code[:8] for c in found.candidates if _digits_ok(c.code)][:MAX_CODES]
    codes: dict[str, GoodsCode] = {}
    rows: list[str] = []
    applying: list[Passage] = []
    for candidate in candidates:
        level, under = await _expand(candidate, declarable, on)
        new = [c for c in under if c.code not in codes][: MAX_OFFERED - len(codes)]
        if level != candidate and new:
            rows.append(
                f"{candidate}: no declarable code on {on}; the codes under {level} instead:"
            )
        rows += [f"{c.code} {c.description}" for c in new]
        codes |= {c.code: c for c in new}
        applying += [p for p in await knowledge.notes_for(level) if p not in applying]
    version = suggester_version(model)
    if not codes:
        empty = HsSuggestion(line_key=goods.line_key, suggester_version=version, codes=())
        return empty, tuple(traces)
    second = _numbered([*applying, *rulings])
    chosen, trace2 = await client.structured(
        model=model,
        system=load_prompt(CHOOSE_PROMPT).text,
        user=(TextPart(text=_goods(goods) + _codes(rows) + _passages(second)),),
        response_model=HsChoice,
        params=PARAMS,
    )
    suggested: list[SuggestedCode] = []
    for choice in chosen.ranked:
        offered = codes.get(choice.code)
        if offered is None or any(s.code == offered.code for s in suggested):
            continue  # not a code TARIC offered: dropped, never trusted
        suggested.append(
            SuggestedCode(
                code=offered.code,
                description=offered.description,
                reasoning=choice.reasoning.strip(),
                sources=tuple(second[i].reference for i in choice.sources if i in second),
                support=sum(1 for r in rulings if any(c[:6] == offered.code[:6] for c in r.codes)),
            )
        )
    suggestion = HsSuggestion(
        line_key=goods.line_key, suggester_version=version, codes=tuple(suggested[:MAX_CODES])
    )
    return suggestion, (*traces, trace2)


async def _expand(
    candidate: str, declarable: DeclarableCodes, on: date
) -> tuple[str, tuple[GoodsCode, ...]]:
    """The candidate's declarable codes, or those of the nearest level up that has some."""
    levels = [candidate, *(candidate[:n] for n in WIDER_DIGITS if n < len(candidate))]
    for level in levels:
        if found := await declarable.under(level, on):
            return level, found
    return candidate, ()


def _digits_ok(code: str) -> bool:
    return code.isdigit() and len(code) in CANDIDATE_DIGITS


def _numbered(passages: Sequence[Passage]) -> dict[str, Passage]:
    return {f"P{index}": passage for index, passage in enumerate(passages, start=1)}


def _goods(goods: GoodsToClassify) -> str:
    origin = f"\nOrigin: {goods.origin}" if goods.origin else ""
    return f"BEGIN_GOODS\n{goods.description}{origin}\nEND_GOODS\n\n"


def _codes(rows: Sequence[str]) -> str:
    return "BEGIN_CODES\n" + "\n".join(rows) + "\nEND_CODES\n\n"


def _passages(numbered: dict[str, Passage]) -> str:
    blocks = [
        f"[{pid}] {p.reference} ({', '.join(p.codes)}; {p.language})\n{p.title}\n"
        f"{p.text[:PASSAGE_CHARS]}"
        for pid, p in numbered.items()
    ]
    return "BEGIN_PASSAGES\n" + "\n\n".join(blocks) + "\nEND_PASSAGES"
