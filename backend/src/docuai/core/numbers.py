"""Exact customs numbers: parse printed numeric tokens to Decimal, never via float.

Ported from customs_automation core/observations.py (ExactCustomsNumber), with
these fixes (docs/porting.md):

- The decimal separator is an explicit input, not inferred from a hard-coded
  locale list. Callers pass what the document uses, or ``None`` when unknown.
- A token whose reading is unclear is marked ``ambiguous`` instead of guessed:
  "1.226" or "1,226" with an unknown separator could be 1.226 or 1226.
- With a known separator, the other character must form valid groups of three
  digits; "12.5" with a ``","`` decimal separator is ambiguous, not 125.
- ``from_legacy_float`` is gone: there are no legacy floats here.

This module and core/validators are the only places allowed to use ``re``.
"""

import re
from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field

type DecimalSeparator = Literal[",", "."]

_SPACES = ("\u00a0", "\u202f", "\u2009", " ", "'")
_GROUPED = {
    ",": re.compile(r"[-+]?\d{1,3}(\.\d{3})+(,\d+)?"),
    ".": re.compile(r"[-+]?\d{1,3}(,\d{3})+(\.\d+)?"),
}
_PLAIN = re.compile(r"[-+]?\d+([.,]\d+)?")
_SINGLE_GROUP = re.compile(r"[-+]?\d{1,3}[.,]\d{3}")
# A number, then words without digits ("935 PACKAGES", "40 big bags").
_NUMBER_THEN_WORD = re.compile(r"\s*([-+]?\d[\d.,\s']*?)\s*([^\W\d_][^\d]*?)\s*")


class ExactCustomsNumber(BaseModel):
    """A parsed number that keeps its raw token and how it was read."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: str = "exact_customs_number.v2"
    raw_token: str
    canonical: str | None
    value: Decimal | None
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    scale: int | None = Field(default=None, ge=0)
    decimal_separator: DecimalSeparator | None = None
    ambiguous: bool = False
    currency_mismatch: bool = False
    rounding_applied: bool = False

    @classmethod
    def parse(
        cls,
        raw_token: str,
        *,
        decimal_separator: DecimalSeparator | None,
        currency: str | None = None,
    ) -> Self:
        """Parse a token such as ``1.226,50`` or ``(1,234.00)``.

        Raises ValueError when the token is not a number at all.
        """
        token = raw_token.strip()
        negative = token.startswith("(") and token.endswith(")")
        if negative:
            token = token[1:-1].strip()
        for space in _SPACES:
            token = token.replace(space, "")
        separator = decimal_separator or _infer_separator(token)
        if separator is None:
            return cls._ambiguous(raw_token, currency, decimal_separator)
        if not _is_well_formed(token, separator):
            if _PLAIN.fullmatch(token) or _GROUPED["," if separator == "." else "."].fullmatch(
                token
            ):
                return cls._ambiguous(raw_token, currency, decimal_separator)
            raise ValueError(f"not a customs number: {raw_token!r}")
        grouping = "." if separator == "," else ","
        normalized = token.replace(grouping, "").replace(separator, ".")
        if negative and not normalized.startswith("-"):
            normalized = f"-{normalized}"
        try:
            value = Decimal(normalized)
        except InvalidOperation as exc:
            raise ValueError(f"not a customs number: {raw_token!r}") from exc
        return cls(
            raw_token=raw_token,
            canonical=format(value, "f"),
            value=value,
            currency=currency,
            scale=_decimal_scale(value),
            decimal_separator=separator,
        )

    @classmethod
    def _ambiguous(
        cls, raw_token: str, currency: str | None, decimal_separator: DecimalSeparator | None
    ) -> Self:
        return cls(
            raw_token=raw_token,
            canonical=None,
            value=None,
            currency=currency,
            decimal_separator=decimal_separator,
            ambiguous=True,
        )

    def quantize(self, exponent: Decimal, *, currency: str | None = None) -> Self:
        """Return an explicitly rounded copy (half up), recording a currency mismatch."""
        if self.value is None:
            return self
        rounded = self.value.quantize(exponent, rounding=ROUND_HALF_UP)
        return self.model_copy(
            update={
                "canonical": format(rounded, "f"),
                "value": rounded,
                "currency": currency or self.currency,
                "scale": _decimal_scale(rounded),
                "currency_mismatch": bool(currency and self.currency and currency != self.currency),
                "rounding_applied": rounded != self.value,
            }
        )


def document_separator(
    printed: Iterable[str], stated: DecimalSeparator | None
) -> DecimalSeparator | None:
    """The document's decimal separator, decided by its own unambiguous numbers.

    When every number that settles it ("18,240.00", "1.250,00", "1250.00") agrees, that
    separator wins over the one the model stated; otherwise the stated one stands.
    """
    return settled_separator(printed) or stated


def settled_separator(printed: Iterable[str]) -> DecimalSeparator | None:
    """The separator these numbers settle on their own: the one every number that reads
    only one way agrees on. None when none of them settles it or they contradict each other.
    """
    found = {
        separator
        for text in printed
        if ("," in text or "." in text) and (separator := _infer_separator(text)) is not None
    }
    return found.pop() if len(found) == 1 else None


def reads_two_ways(raw_token: str) -> bool:
    """A single group of three digits ("22.000", "1,226"): thousands or decimals, the token
    alone can't tell. False for anything that isn't a number."""
    try:
        return ExactCustomsNumber.parse(raw_token, decimal_separator=None).ambiguous
    except ValueError:
        return False


def number_and_word(text: str) -> tuple[str, str] | None:
    """Split "935 PACKAGES" into ("935", "PACKAGES"): a number followed by words that hold
    no digit. None for a bare number, a bare word or anything with a second number."""
    match = _NUMBER_THEN_WORD.fullmatch(text)
    return None if match is None else (match.group(1).strip(), match.group(2).strip())


def _infer_separator(token: str) -> DecimalSeparator | None:
    """Infer the decimal separator only when the token itself makes it certain."""
    if "," in token and "." in token:
        return "," if token.rfind(",") > token.rfind(".") else "."
    if _SINGLE_GROUP.fullmatch(token):
        return None  # "1,226" / "1.226": thousands or decimals, can't tell
    if token.count(",") > 1:
        return "."  # "1,234,567": commas can only be grouping
    if token.count(".") > 1:
        return ","
    return "," if "," in token else "."


def _is_well_formed(token: str, separator: DecimalSeparator) -> bool:
    grouping = "." if separator == "," else ","
    if grouping in token:
        return _GROUPED[separator].fullmatch(token) is not None
    return (
        _PLAIN.fullmatch(token.replace(separator, ".")) is not None and token.count(separator) <= 1
    )


def _decimal_scale(value: Decimal) -> int:
    exponent = value.as_tuple().exponent
    return max(-exponent, 0) if isinstance(exponent, int) else 0
