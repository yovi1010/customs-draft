"""Measurement unit families: a closed lexicon from unit token to canonical code.

Ported from customs_automation core/measurement_units.py. Changes (docs/porting.md):

- Lookup is exact on the unit token the extractor returns. The old regex
  fallbacks that dug units out of free text ("13300.00KGS") are gone: finding
  values in text is extraction's job.
- Canonical codes are UN/ECE Rec. 20 commercial units (KGM, PCE …) and
  Rec. 21 package kinds (PX, CT …).
- Pallets are PACKAGES and pieces are COUNT. They never compare (ARCHITECTURE.md §6.3).
- A token that means two things ("MTS": metric tons or metres) is read by the kind of
  field it is on, from ``_BY_DIMENSION``: on a mass field it is tonnes, on a length field
  metres. Alone, or on a field of another kind, it stays unread; a mass in a unit nobody
  can read is shown to the user (MASS-04), never guessed.
"""

from decimal import Decimal
from enum import StrEnum
from typing import Final


class UnitFamily(StrEnum):
    MASS = "mass"
    COUNT = "count"
    PACKAGES = "packages"
    VOLUME = "volume"
    LENGTH = "length"
    UNKNOWN = "unknown"


_ALIASES: Final[dict[UnitFamily, dict[str, str]]] = {
    UnitFamily.MASS: {
        "kg": "KGM", "kgs": "KGM", "kgm": "KGM", "kilogram": "KGM", "kilograms": "KGM",
        "g": "GRM", "gr": "GRM", "grm": "GRM", "gram": "GRM", "grams": "GRM",
        "t": "TNE", "mt": "TNE", "tne": "TNE", "ton": "TNE", "tons": "TNE",
        "tonne": "TNE", "tonnes": "TNE", "to": "TNE", "tn": "TNE",
        "кг": "KGM", "т": "TNE", "тон": "TNE", "тона": "TNE",
        "lb": "LBR", "lbs": "LBR", "lbr": "LBR", "pound": "LBR", "pounds": "LBR",
    },
    UnitFamily.COUNT: {
        "pce": "PCE", "pcs": "PCE", "pc": "PCE", "piece": "PCE", "pieces": "PCE",
        "unit": "PCE", "units": "PCE", "nar": "PCE", "npr": "PCE", "ea": "PCE", "each": "PCE",
        "adet": "PCE", "stück": "PCE", "stk": "PCE",
    },
    UnitFamily.PACKAGES: {
        "pallet": "PX", "pallets": "PX", "pal": "PX", "plt": "PX", "px": "PX",
        "bag": "BG", "bags": "BG", "bg": "BG",
        "bigbag": "JB", "bigbags": "JB", "jb": "JB", "jumbobag": "JB", "jumbobags": "JB",
        "carton": "CT", "cartons": "CT", "ctn": "CT", "ctns": "CT", "ct": "CT",
        "box": "BX", "boxes": "BX", "bx": "BX",
        "case": "CS", "cases": "CS", "cs": "CS",
        "drum": "DR", "drums": "DR", "dr": "DR",
        "package": "PK", "packages": "PK", "pkg": "PK", "pkgs": "PK", "pk": "PK",
        "colli": "PK", "kolli": "PK", "kap": "PK",
        "koli": "CT",  # Turkish: a carton box
        "roll": "RO", "rolls": "RO", "ro": "RO",
    },
    UnitFamily.VOLUME: {
        "l": "LTR", "lt": "LTR", "ltr": "LTR", "litre": "LTR", "litres": "LTR",
        "liter": "LTR", "liters": "LTR",
        "ml": "MLT", "mlt": "MLT",
        "m3": "MTQ", "cbm": "MTQ", "mtq": "MTQ",
    },
    UnitFamily.LENGTH: {
        "m": "MTR", "mtr": "MTR", "metre": "MTR", "metres": "MTR", "meter": "MTR",
        "meters": "MTR", "lm": "MTR",
        "cm": "CMT", "cmt": "CMT", "mm": "MMT", "mmt": "MMT",
    },
}  # fmt: skip

# Tokens that mean two things, read by the kind of field they are on (UN/ECE Rec. 20).
# "MTS" is metric tons in bulk trade and metres in textiles and pipes.
_BY_DIMENSION: Final[dict[UnitFamily, dict[str, str]]] = {
    UnitFamily.MASS: {"mts": "TNE", "mtons": "TNE"},
    UnitFamily.LENGTH: {"mts": "MTR"},
}

_TOKEN_TO_CODE: Final[dict[str, str]] = {
    token: code for aliases in _ALIASES.values() for token, code in aliases.items()
}
_CODE_TO_FAMILY: Final[dict[str, UnitFamily]] = {
    code: family
    for family, aliases in (*_ALIASES.items(), *_BY_DIMENSION.items())
    for code in aliases.values()
}
_KG_PER_UNIT: Final[dict[str, Decimal]] = {
    "KGM": Decimal(1),
    "GRM": Decimal("0.001"),
    "TNE": Decimal(1000),
    "LBR": Decimal("0.45359237"),
}


def _fold(token: str) -> str:
    folded = token.strip().casefold().replace("³", "3")
    return "".join(char for char in folded if char.isalnum())


def canonical_unit(token: str, dimension: UnitFamily | None = None) -> str | None:
    """The canonical code for a unit token, or None when it isn't in the lexicon.

    ``dimension`` is the kind of field the token is on (a mass field: MASS); it settles a
    token that means two things. Without it such a token stays None."""
    folded = _fold(token)
    code = _TOKEN_TO_CODE.get(folded)
    if code is None and dimension is not None:
        code = _BY_DIMENSION.get(dimension, {}).get(folded)
    return code


def unit_family(token: str, dimension: UnitFamily | None = None) -> UnitFamily:
    code = canonical_unit(token, dimension)
    return UnitFamily.UNKNOWN if code is None else _CODE_TO_FAMILY[code]


_MEASURES: Final = frozenset({UnitFamily.MASS, UnitFamily.VOLUME, UnitFamily.LENGTH})


def is_measure(token: str) -> bool:
    """A unit of what is weighed or measured (kg, litres, metres), under any reading."""
    return any(unit_family(token, d) in _MEASURES for d in (None, *_BY_DIMENSION))


def to_kg(amount: Decimal, token: str) -> Decimal | None:
    """Convert a mass amount to kilograms; None when the unit is not a mass unit."""
    code = canonical_unit(token, UnitFamily.MASS)
    factor = _KG_PER_UNIT.get(code) if code else None
    return None if factor is None else amount * factor
