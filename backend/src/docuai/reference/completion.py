"""A printed commodity code checked and completed against the TARIC nomenclature.

The chapter's nomenclature on the declaration date is read in one download
(reference/nomenclature.py), so a code's subdivisions are listed, not guessed: a 6- or
8-digit code is completed by the declarable codes under it, a 10-digit code is valid when
it is declarable. Exactly one declarable result completes the code; several are offered as
candidates (HS-02); a printed 10-digit code that isn't declarable is invalid (HS-01) and
offers the declarable codes of its CN8 code. A code TARIC doesn't know is not found.
"""

from datetime import date

from docuai.draft.taric import CodeLookup, GoodsCode
from docuai.reference.taric import TaricClient

# HS chapters: 01-97 (77 is reserved) plus TARIC's chapter 98. Others are never asked for.
CHAPTERS = frozenset(f"{n:02d}" for n in range(1, 99)) - {"77"}


async def lookup_code(client: TaricClient, printed: str, on: date) -> CodeLookup:
    digits = "".join(ch for ch in printed if ch.isdigit())
    base = {"printed": digits, "reference_date": on.isoformat()}
    if len(digits) not in (6, 8, 10) or digits[:2] not in CHAPTERS:
        return CodeLookup(**base, status="not_found")
    tree = await client.chapter(digits[:2], on)
    if len(digits) == 10:
        found = tree.find(digits)
        if found is None:
            return CodeLookup(**base, status="not_found")
        if found.declarable:
            return CodeLookup(**base, status="valid", code=digits, candidates=(found,))
        options = tree.declarable_under(digits[:8])
        return CodeLookup(**base, status="invalid", candidates=options)
    options = tree.declarable_under(digits)
    if len(options) == 1:
        return CodeLookup(**base, status="completed", code=options[0].code, candidates=options)
    return CodeLookup(**base, status="ambiguous" if options else "not_found", candidates=options)


async def heading_codes(client: TaricClient, heading: str, on: date) -> tuple[GoodsCode, ...]:
    """The declarable codes under a 4-digit heading on that date."""
    if len(heading) != 4 or heading[:2] not in CHAPTERS:
        return ()
    tree = await client.chapter(heading[:2], on)
    return tree.declarable_under(heading)
