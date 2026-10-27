"""Currencies as printed -> ISO 4217, from CLDR data (via Babel), not code branches.

Accepted: an ISO code, a CLDR currency name in any of our locales ("Euro", "евро",
"US dollars"), or a symbol in SYMBOLS. A sign several currencies print is not in
SYMBOLS ("$": USD, CAD, AUD, MXN …), so it gives None rather than a guess.
"""

from functools import lru_cache
from typing import Final

from babel import Locale
from babel.numbers import get_currency_name, list_currencies

from docuai.core.countries import NAME_LOCALES
from docuai.core.text import fold

# Signs only one currency prints. Keys are compared after folding.
SYMBOLS: Final[dict[str, str]] = {
    "€": "EUR", "£": "GBP", "₺": "TRY", "лв": "BGN", "₽": "RUB", "₴": "UAH", "zł": "PLN",
    "kč": "CZK", "₹": "INR", "₩": "KRW", "us$": "USD", "usd$": "USD",
    "tl": "TRY", "rmb": "CNY",
}  # fmt: skip


@lru_cache(maxsize=1)
def _codes() -> frozenset[str]:
    return frozenset(code for code in list_currencies() if len(code) == 3 and code.isalpha())


@lru_cache(maxsize=1)
def _names() -> dict[str, str]:
    codes = _codes()
    names: dict[str, str] = {}
    for locale in NAME_LOCALES:
        for code, name in Locale.parse(locale).currencies.items():
            if code in codes:
                names.setdefault(fold(name), code)
                names.setdefault(fold(get_currency_name(code, count=2, locale=locale)), code)
    for symbol, code in SYMBOLS.items():
        names.setdefault(fold(symbol) or symbol, code)
    return names


def currency_code(printed: str) -> str | None:
    """ISO 4217 code for a printed code, name or unambiguous sign, or None."""
    stripped = printed.strip()
    if stripped.upper() in _codes():
        return stripped.upper()
    return _names().get(fold(stripped) or stripped)
