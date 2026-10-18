"""HS suggestions as projection inputs (ARCHITECTURE.md §6.2 ``Suggestion``, §10.1).

The ``hs_suggest`` stage proposes declarable codes for a line without a valid code; the
projection fills the line's empty commodity code with the first one, for checking.
"""

from pydantic import BaseModel, ConfigDict


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SuggestedCode(_Frozen):
    code: str  # 10 digits, declarable on the declaration date
    description: str  # TARIC's text for the code
    reasoning: str
    sources: tuple[str, ...]  # passage references, e.g. "WCO EN 68.06", "BTI DEBTI1234/24"
    support: int  # retrieved rulings under the same 6-digit subheading (computed, not judged)


class HsSuggestion(_Frozen):
    line_key: str
    suggester_version: str
    codes: tuple[SuggestedCode, ...]  # best first; at most 3
