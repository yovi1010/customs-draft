"""EORI number format: a two-letter country code followed by up to 15 letters or digits."""

import re

_EORI = re.compile(r"[A-Z]{2}[0-9A-Z]{1,15}")


def is_eori(value: str) -> bool:
    return _EORI.fullmatch(value.replace(" ", "").upper()) is not None
