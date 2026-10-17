"""Text folding for lookups of printed names (countries, currencies, Incoterms)."""

import unicodedata
from typing import Final

# Cyrillic letters OCR puts into Latin words (TURKEY with a Cyrillic KA), after casefold.
_LOOKALIKES: Final = {
    "A": "a", "VE": "b", "IE": "e", "KA": "k", "EM": "m", "EN": "h", "O": "o", "ER": "p",
    "ES": "c", "TE": "t", "U": "y", "HA": "x", "BYELORUSSIAN-UKRAINIAN I": "i", "DZE": "s",
    "JE": "j",
}  # fmt: skip
_TO_LATIN: Final = str.maketrans(
    {
        unicodedata.lookup(f"CYRILLIC SMALL LETTER {name}"): latin
        for name, latin in _LOOKALIKES.items()
    }
)


def fold(text: str) -> str:
    """Case- and accent-insensitive; abbreviation dots dropped, other punctuation is a space.

    A word mixing Latin and Cyrillic letters is read as Latin: OCR confuses look-alikes.
    """
    decomposed = unicodedata.normalize("NFKD", text.casefold().replace(".", ""))
    kept = [
        char if char.isalnum() else " " for char in decomposed if not unicodedata.combining(char)
    ]
    return " ".join(_latin_if_mixed(word) for word in "".join(kept).split())


def _latin_if_mixed(word: str) -> str:
    scripts = {unicodedata.name(char, "").split(" ", 1)[0] for char in word}
    return word.translate(_TO_LATIN) if {"LATIN", "CYRILLIC"} <= scripts else word
