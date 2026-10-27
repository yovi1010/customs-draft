"""The shape of a commodity code, for numbers read from a document (MASS-05, PKG-03)."""

from decimal import Decimal

_CHAPTERS = range(1, 98)  # HS chapters 01-97


def code_digits(text: str) -> str:
    """The digits of a printed code: "8481 80" and "8481.80" are "848180"."""
    return "".join(ch for ch in text if ch.isdigit())


def whole_digits(value: Decimal) -> str | None:
    """A whole, positive number as its digits ("89429090"), else None."""
    if value <= 0 or value != value.to_integral_value():
        return None
    return str(int(value))


def has_code_shape(digits: str, lengths: tuple[int, ...]) -> bool:
    """A number of one of the code lengths whose first two digits are an HS chapter."""
    return len(digits) in lengths and int(digits[:2]) in _CHAPTERS
