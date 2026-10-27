"""Correctness rules of the CMR accuracy evaluation (tools/cmr_eval.py).

The same rules as the earlier hand-labelled CMR benchmark (its ``score_field`` and text
helpers), reimplemented here without ``re`` (rule 10) so the numbers stay comparable:

- names: folded (accents, legal forms and filler words dropped), similarity is the best of
  the direct and the token-sorted SequenceMatcher ratio, raised to 0.95 when every expected
  token is in the reading; correct at >= 0.85;
- countries: ISO alpha-2 equality (a reading is mapped to a code first);
- weights and counts: European number formats, correct within max(0.5, 0.2 %);
- a gold value '' (not on the document) is correct only when nothing was read;
  '?' (illegible to the reviewer) is not scored.
"""

import unicodedata
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher

from docuai.core.countries import country_code

NAME_OK = Decimal("0.85")
CLOSE = Decimal("0.7")  # a wrong name this similar is "close": a person confirms it in a second
NAMES = ("sender_name", "consignee_name")
NUMBERS = ("gross_weight_kg", "packages_count")
COUNTRIES = ("sender_country", "consignee_country")
CORE = ("sender_name", "consignee_name", "sender_country", "consignee_country", *NUMBERS)
HEADLINE = (*NAMES, *NUMBERS)

# Legal-form tokens and filler words dropped before comparing company names.
LEGAL = frozenset({
    "srl", "sro", "sr", "spa", "se", "co", "kg", "nv", "bv", "gmbh", "ag", "ab", "uab", "sa",
    "sas", "sarl", "ltd", "llc", "inc", "oy", "oyj", "as", "kft", "sp", "zoo", "bvba", "vof",
    "cv", "snc", "sl", "gmbhco", "kgaa", "ohg", "eg", "ug", "plc", "doo", "ood", "eood", "ad",
    "sia", "ou", "aps", "a/s", "the", "und", "and", "cie", "et", "e", "di", "de",
})  # fmt: skip
_LOWER = frozenset("abcdefghijklmnopqrstuvwxyz")
_KEPT = _LOWER | frozenset("0123456789")
_EMPTY = frozenset({"", "null", "none", "n/a", "-"})


def _is_word(char: str) -> bool:
    return char.isalnum() or char == "_"


def _polish_legal_form(s: str) -> str:
    """'sp. z o.o.' (and 'sp z oo', 'sp.z o.o') at a word start -> ' spzoo '."""
    out: list[str] = []
    i = 0
    while i < len(s):
        at_word = s.startswith("sp", i) and (i == 0 or not _is_word(s[i - 1]))
        end = _match_spzoo(s, i + 2) if at_word else None
        if end is None:
            out.append(s[i])
            i += 1
        else:
            out.append(" spzoo ")
            i = end
    return "".join(out)


def _match_spzoo(s: str, i: int) -> int | None:
    """The end of '.? z o.? o.?' (spaces allowed between) from ``i``, or None."""

    def dot(at: int) -> int:
        return at + 1 if s.startswith(".", at) else at

    def spaces(at: int) -> int:
        while at < len(s) and s[at].isspace():
            at += 1
        return at

    i = spaces(dot(i))
    if not s.startswith("z", i):
        return None
    i = spaces(i + 1)
    if not s.startswith("o", i):
        return None
    i = spaces(dot(i + 1))
    if not s.startswith("o", i):
        return None
    return dot(i + 1)


def fold(value: str) -> str:
    """Casefold, strip accents, s.r.l. -> srl, punctuation -> space, ae/oe/ue -> a/o/u."""
    s = unicodedata.normalize("NFKD", value)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    for old, new in (("ß", "ss"), ("ø", "o"), ("æ", "ae"), ("ł", "l"), ("đ", "d")):
        s = s.replace(old, new)
    s = _polish_legal_form(s)
    s = "".join(  # a dot between two letters goes: s.r.l. -> srl.
        c
        for i, c in enumerate(s)
        if not (c == "." and 0 < i < len(s) - 1 and s[i - 1] in _LOWER and s[i + 1] in _LOWER)
    )
    s = "".join(c if c in _KEPT else " " for c in s)
    out: list[str] = []
    i = 0
    while i < len(s):  # Roechling == Rochling: 'oe' after a letter -> 'o'
        if s.startswith("oe", i) and i > 0 and s[i - 1] in _LOWER:
            out.append("o")
            i += 2
        else:
            out.append(s[i])
            i += 1
    s = "".join(out).replace("ae", "a").replace("ue", "u")
    return " ".join(s.split())


def norm_name(value: str) -> str:
    return " ".join(t for t in fold(value).split() if t not in LEGAL and t != "spzoo")


def is_empty(value: str | Decimal | None) -> bool:
    return value is None or str(value).strip().lower() in _EMPTY


def name_similarity(expected: str, got: str) -> Decimal:
    a, b = norm_name(expected), norm_name(got)
    if not a or not b:
        return Decimal(0)
    direct = SequenceMatcher(None, a, b).ratio()
    tokens = SequenceMatcher(None, " ".join(sorted(a.split())), " ".join(sorted(b.split())))
    best = Decimal(str(max(direct, tokens.ratio())))
    if set(a.split()) <= set(b.split()):
        best = max(best, Decimal("0.95"))
    return best


def to_number(value: str | Decimal | None) -> Decimal | None:
    """European formats: '21.026' -> 21026, '6.179,01' -> 6179.01, '18 450' -> 18450."""
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    s = str(value).strip()
    start = next((i for i, c in enumerate(s) if c.isdecimal()), None)
    if start is None:
        return None
    end = start
    while end < len(s) and (s[end].isdecimal() or s[end].isspace() or s[end] in ".,'"):
        end += 1
    s = "".join(c for c in s[start:end] if not c.isspace() and c != "'").rstrip(".,")
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        parts = s.split(",")
        thousands = len(parts) > 2 or (
            len(parts[1]) == 3 and 0 < len(parts[0]) <= 3 and parts[0] != "0"
        )
        s = s.replace(",", "") if thousands else s.replace(",", ".")
    elif s.count(".") > 1:
        s = s.replace(".", "")
    elif "." in s:
        whole, frac = s.split(".")
        if len(frac) == 3 and 0 < len(whole) <= 3 and whole != "0":  # '21.026' = 21026
            s = whole + frac
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def to_country(value: str) -> str:
    """A reading as ISO alpha-2: a code, or a name DocuAI's country table knows."""
    s = value.strip()
    if s.upper() == "UK":
        return "GB"
    return country_code(s) or s.upper()[:2]


def score_field(
    field: str, expected: str | Decimal | None, got: str | Decimal | None
) -> tuple[bool, Decimal]:
    """(correct, similarity). ``expected`` None: the value is not on the document."""
    if expected is None:
        ok = is_empty(got)
        return ok, Decimal(int(ok))
    if got is None or is_empty(got):
        return False, Decimal(0)
    if field in COUNTRIES:
        ok = to_country(str(got)) == str(expected).strip().upper()
        return ok, Decimal(int(ok))
    if field in NAMES:
        similarity = name_similarity(str(expected), str(got))
        return similarity >= NAME_OK, similarity.quantize(Decimal("0.001"))
    if field in NUMBERS:
        e, g = to_number(expected), to_number(got)
        if e is None:
            return False, Decimal(0)
        ok = g is not None and abs(g - e) <= max(Decimal("0.5"), Decimal("0.002") * e)
        return ok, Decimal(int(ok))
    ok = str(expected).strip().lower() == str(got).strip().lower()
    return ok, Decimal(0)


def gold_expected(
    fields: Mapping[str, str | Decimal | None],
) -> dict[str, str | Decimal | None]:
    """Gold field values -> {field: expected}: '' -> None (must read nothing), '?' skipped."""
    out: dict[str, str | Decimal | None] = {}
    for field in CORE:
        value = fields.get(field)
        if value is None or str(value).strip() == "?":
            continue
        out[field] = None if str(value).strip() == "" else value
    return out
