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


def compact(text: str) -> str:
    """Folded and without spaces, so "BF 395" meets "BF395"."""
    return fold(text).replace(" ", "")


def trigram_similarity(a: str, b: str) -> float:
    """Dice coefficient of the character trigrams of two compacted texts (0..1)."""
    left, right = compact(a), compact(b)
    grams_a = {left[i : i + 3] for i in range(len(left) - 2)}
    grams_b = {right[i : i + 3] for i in range(len(right) - 2)}
    if not grams_a or not grams_b:
        return 0.0
    return 2 * len(grams_a & grams_b) / (len(grams_a) + len(grams_b))
