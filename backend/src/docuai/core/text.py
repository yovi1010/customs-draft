"""Text folding for lookups of printed names (countries, currencies, Incoterms)."""

import unicodedata


def fold(text: str) -> str:
    """Case- and accent-insensitive; abbreviation dots dropped, other punctuation is a space."""
    decomposed = unicodedata.normalize("NFKD", text.casefold().replace(".", ""))
    kept = [
        char if char.isalnum() else " " for char in decomposed if not unicodedata.combining(char)
    ]
    return " ".join("".join(kept).split())
