"""Customs knowledge for HS suggestions (ARCHITECTURE.md §10.1, §17.2): passages and search.

A passage is one citable piece of text: a section or chapter legal note, a CN explanatory
note, a WCO explanatory note, or a BTI ruling. ``codes`` are the nomenclature codes it
applies to (a section's notes apply to its chapters). The store behind ``KnowledgeSearch``
lives in ``db``; the HS suggester only sees this interface.
"""

from collections.abc import Sequence
from datetime import date
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict

type KnowledgeSource = Literal["legal_note", "cn_note", "wco_note", "bti"]

LICENCES: dict[KnowledgeSource, str] = {
    "legal_note": "public",  # part of the nomenclature (CN regulation)
    "cn_note": "public",  # EU Official Journal
    "wco_note": "wco",  # WCO copyright: demo and evaluation only (§17.2)
    "bti": "public",  # EBTI
}


class Passage(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    source: KnowledgeSource
    reference: str  # how a citation names it, e.g. "Chapter 39 note", "BTI DEBTI1234/24"
    codes: tuple[str, ...]  # digits only: "39", "3904", "390410", "3904100080"
    language: str  # ISO 639-1
    title: str
    text: str
    valid_from: date | None = None  # BTI rulings
    valid_to: date | None = None


class Embedder(Protocol):
    """Text to vectors for meaning search (llm/embeddings.py)."""

    model: str

    async def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class KnowledgeSearch(Protocol):
    async def search(
        self,
        query: str,
        *,
        sources: tuple[KnowledgeSource, ...],
        code_prefix: str = "",
        limit: int = 10,
    ) -> tuple[Passage, ...]:
        """Best matches first (by words, and by meaning when the store has vectors);
        ``code_prefix`` keeps passages under that code."""
        ...

    async def notes_for(self, code: str) -> tuple[Passage, ...]:
        """Every note (legal, CN, WCO) that applies to ``code``: section to subheading."""
        ...
