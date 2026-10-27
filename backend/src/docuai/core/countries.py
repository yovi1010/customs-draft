"""Country names as printed -> ISO 3166-1 alpha-2, from CLDR data (via Babel), not code branches.

Documents print countries in any language and form ("Turkey", "Türkiye", "Турция",
"Republic of Türkiye", "P.R. China"). The lookup covers CLDR's territory names in the
locales below plus a short alias list (data); a lead-in such as "Made in" is skipped.
An unknown name returns None: the value stays as printed and the field is not filled,
rather than guessed.
"""

from functools import lru_cache
from typing import Final

from babel import Locale

from docuai.core.text import fold

# Languages our documents and users come in. Adding one is data, not code.
NAME_LOCALES: Final = (
    "en", "bg", "tr", "de", "fr", "it", "es", "pt", "nl", "ro", "pl", "cs", "sk", "hu",
    "el", "ru", "uk", "sr", "hr", "sl", "zh", "ja", "ko", "ar",
)  # fmt: skip

# Forms CLDR doesn't list but documents use. Keys are compared after folding.
ALIASES: Final[dict[str, str]] = {
    "turkey": "TR", "republic of turkey": "TR", "republic of turkiye": "TR",
    "prc": "CN", "pr china": "CN", "peoples republic of china": "CN",
    "uk": "GB", "great britain": "GB", "england": "GB",
    "usa": "US", "us": "US", "united states of america": "US",
    "holland": "NL", "korea": "KR", "south korea": "KR", "russia": "RU",
    "republic of korea": "KR", "korea republic of": "KR", "hong kong": "HK",
    "taiwan roc": "TW", "roc": "TW", "republic of china": "TW",
    "macedonia": "MK", "republic of macedonia": "MK", "македония": "MK",
    "tc": "TR",  # T.C., Türkiye Cumhuriyeti
}  # fmt: skip

# Words printed before a country name ("Made in Taiwan"). Compared after folding.
LEAD_INS: Final = ("made in", "product of", "country of origin")

# Not countries: CLDR also lists regions (001, 150), EU, EZ, UN, QO, XA/XB …
_EXCLUDED: Final = frozenset({"EU", "EZ", "UN", "QO", "XA", "XB", "XK", "ZZ"})


@lru_cache(maxsize=1)
def _codes() -> frozenset[str]:
    return frozenset(
        code
        for code in Locale("en").territories
        if isinstance(code, str) and len(code) == 2 and code.isalpha() and code not in _EXCLUDED
    )


@lru_cache(maxsize=1)
def _names() -> dict[str, str]:
    codes = _codes()
    names: dict[str, str] = {}
    for locale in NAME_LOCALES:
        for code, name in Locale.parse(locale).territories.items():
            if code in codes:
                names.setdefault(fold(name), code)
    for alias, code in ALIASES.items():
        names.setdefault(fold(alias), code)
    return names


def is_country_code(code: str) -> bool:
    return code.upper() in _codes()


def country_code(printed: str) -> str | None:
    """ISO alpha-2 for a printed code or name, or None when it isn't a known country."""
    stripped = printed.strip()
    if len(stripped) == 2 and stripped.isalpha() and is_country_code(stripped):
        return stripped.upper()
    folded = fold(stripped)
    for lead_in in LEAD_INS:
        if folded.startswith(f"{lead_in} "):
            folded = folded.removeprefix(f"{lead_in} ")
            break
    return _names().get(folded)


def _trailing_country(printed: str) -> tuple[str, str] | None:
    """('Varna', 'BG') for 'Varna, Bulgaria': a country after the last comma or slash."""
    for separator in (",", "/"):
        head, found, tail = printed.rpartition(separator)
        code = country_code(tail) if found and head.strip() else None
        if code is not None:
            return head.strip(), code
    return None


def place_without_country(printed: str) -> str:
    """'Varna, Bulgaria' -> 'Varna': a trailing country name after a comma or slash is dropped."""
    split = _trailing_country(printed)
    return place_without_country(split[0]) if split else printed.strip()


def country_of_place(printed: str) -> str | None:
    """'Gaziantep/Turkey' -> 'TR', 'Turkey' -> 'TR'; a place without a country -> None."""
    split = _trailing_country(printed)
    return split[1] if split else country_code(printed)
