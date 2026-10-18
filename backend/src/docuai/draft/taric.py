"""TARIC lookups as projection inputs (ARCHITECTURE.md §7: reference snapshots, no I/O).

The `reference` stage asks TARIC about each printed commodity code and hands the answers
to the projection as these immutable models; the projection decides what to do with them
(complete a code, raise HS-01/HS-02).
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class GoodsCode(_Frozen):
    code: str  # 10 digits
    description: str
    declarable: bool


type LookupStatus = Literal["valid", "completed", "ambiguous", "invalid", "not_found"]


class CodeLookup(_Frozen):
    """What TARIC says about one printed code on the declaration date.

    valid: the printed 10-digit code is declarable. completed: exactly one declarable
    code continues the printed one. ambiguous: several do (``candidates``). invalid: the
    printed 10-digit code exists but isn't declarable. not_found: TARIC doesn't know it.
    """

    printed: str  # digits only, as printed
    reference_date: str  # ISO date
    status: LookupStatus
    code: str | None = None  # the declarable code when valid or completed
    candidates: tuple[GoodsCode, ...] = ()
