"""Incoterms as printed -> the three-letter rule code (Incoterms 2020, plus 2010's DAT).

Documents print the code ("FCA") or the rule's name ("Ex Works", "EXWORKS",
"Cost, Insurance and Freight"). Names are compared folded and without spaces.
Unknown text gives None rather than a guess.
"""

from typing import Final

from docuai.core.text import fold

NAMES: Final[dict[str, str]] = {
    "EXW": "ex works", "FCA": "free carrier", "CPT": "carriage paid to",
    "CIP": "carriage and insurance paid to", "DAP": "delivered at place",
    "DPU": "delivered at place unloaded", "DDP": "delivered duty paid",
    "FAS": "free alongside ship", "FOB": "free on board", "CFR": "cost and freight",
    "CIF": "cost insurance and freight", "DAT": "delivered at terminal",
}  # fmt: skip
ALIASES: Final[dict[str, str]] = {"c&f": "CFR", "cnf": "CFR", "c and f": "CFR"}


def _key(text: str) -> str:
    return fold(text.replace("&", " and ")).replace(" ", "")


_LOOKUP: Final[dict[str, str]] = {
    **{_key(name): code for code, name in NAMES.items()},
    **{_key(alias): code for alias, code in ALIASES.items()},
    **{code.casefold(): code for code in NAMES},
}


def incoterm_code(printed: str) -> str | None:
    return _LOOKUP.get(_key(printed))
