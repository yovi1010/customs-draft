"""Currencies as printed -> ISO 4217, from CLDR data (via Babel), not code branches.

Accepted: an ISO code, a CLDR currency name in any of our locales ("Euro", "евро",
"US dollars"), or a symbol in SYMBOLS. A sign several currencies print is not in
SYMBOLS ("$": USD, CAD, AUD, MXN …), so it gives None here: SHARED_SIGNS lists which
currencies print it, and draft/currency_signs.py reads it from its document's evidence.
"""

from datetime import date
from functools import lru_cache
from typing import Final

from babel import Locale
from babel.numbers import get_currency_name, get_territory_currencies, list_currencies

from docuai.core.countries import NAME_LOCALES
from docuai.core.text import fold

# Signs only one currency prints. Keys are compared after folding.
SYMBOLS: Final[dict[str, str]] = {
    "€": "EUR", "£": "GBP", "₺": "TRY", "лв": "BGN", "₽": "RUB", "₴": "UAH", "zł": "PLN",
    "kč": "CZK", "₹": "INR", "₩": "KRW", "us$": "USD", "usd$": "USD",
    "tl": "TRY", "rmb": "CNY",
}  # fmt: skip

# Signs several currencies print, and which ones. Keys are the sign as printed, stripped.
SHARED_SIGNS: Final[dict[str, frozenset[str]]] = {
    "$": frozenset({
        "USD", "CAD", "AUD", "NZD", "SGD", "HKD", "TWD", "MXN", "ARS", "CLP", "COP", "UYU",
        "CUP", "DOP", "BSD", "BBD", "BZD", "BMD", "BND", "KYD", "FJD", "GYD", "JMD", "LRD",
        "NAD", "SBD", "SRD", "TTD", "XCD",
    }),
}  # fmt: skip

# The currency a shared sign means when its document says nothing else: in international
# trade a bare "$" is the US dollar. Always shown to the user as a value to check.
SIGN_CONVENTION: Final[dict[str, str]] = {"$": "USD"}

# Countries' currencies are read as of this date, not the clock: the projection is pure.
_CURRENCIES_ON: Final = date(2026, 1, 1)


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


def shared_sign(printed: str) -> str | None:
    """The sign, when the printed currency is one several currencies print ("$")."""
    stripped = printed.strip()
    return stripped if stripped in SHARED_SIGNS else None


def country_currencies(country: str) -> tuple[str, ...]:
    """The currencies a country uses today (CLDR), e.g. "MX" -> ("MXN",); () if unknown."""
    try:
        return tuple(get_territory_currencies(country, start_date=_CURRENCIES_ON))
    except (KeyError, ValueError):
        return ()
