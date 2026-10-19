"""A printed commodity code checked and completed against TARIC (no nomenclature download).

The web service can't list a code's children, so the likely ones are probed, cached like
every call: a CN8 code ends in "00" when TARIC has no subdivision, otherwise in one of
"10".."90"; an HS6 code's CN8 subheadings end in "00".."90". Exactly one declarable
result completes the code; several are offered as candidates (HS-02); a printed 10-digit
code that isn't declarable is invalid (HS-01). A heading's subheadings are probed the same
way ("00".."90"), for the HS suggester when a candidate code has to be widened. Suffixes
outside that pattern are missed: then the code stays incomplete, never guessed.
"""

import asyncio
from datetime import date

from docuai.draft.taric import CodeLookup, GoodsCode
from docuai.reference.taric import TaricClient

SUFFIXES = tuple(f"{n}0" for n in range(10))  # "00", "10", … "90"


async def lookup_code(client: TaricClient, printed: str, on: date) -> CodeLookup:
    digits = "".join(ch for ch in printed if ch.isdigit())
    base = {"printed": digits, "reference_date": on.isoformat()}
    if len(digits) == 10:
        found = await client.describe(digits, on)
        if found is None:
            return CodeLookup(**base, status="not_found")
        if found.declarable:
            return CodeLookup(**base, status="valid", code=digits, candidates=(found,))
        options = await _declarable_children(client, digits[:8], on)
        return CodeLookup(**base, status="invalid", candidates=options)
    if len(digits) == 8:
        options = await _declarable_children(client, digits, on)
    elif len(digits) == 6:
        options = await _under_subheading(client, digits, on)
    else:
        return CodeLookup(**base, status="not_found")
    if len(options) == 1:
        return CodeLookup(**base, status="completed", code=options[0].code, candidates=options)
    return CodeLookup(**base, status="ambiguous" if options else "not_found", candidates=options)


async def heading_codes(client: TaricClient, heading: str, on: date) -> tuple[GoodsCode, ...]:
    """The declarable codes under a 4-digit heading, through its probed subheadings."""
    subheadings = await _existing(client, [heading + s + "0000" for s in SUFFIXES], on)
    nested = await asyncio.gather(*(_under_subheading(client, s.code[:6], on) for s in subheadings))
    return tuple(code for group in nested for code in group)


async def _under_subheading(client: TaricClient, hs6: str, on: date) -> tuple[GoodsCode, ...]:
    cn8s = await _existing(client, [hs6 + s + "00" for s in SUFFIXES], on)
    nested = await asyncio.gather(*(_declarable_children(client, g.code[:8], on) for g in cn8s))
    return tuple(code for group in nested for code in group)


async def _declarable_children(client: TaricClient, cn8: str, on: date) -> tuple[GoodsCode, ...]:
    first = await client.describe(cn8 + "00", on)
    if first is None:
        return ()
    if first.declarable:
        return (first,)
    found = await _existing(client, [cn8 + s for s in SUFFIXES[1:]], on)
    return tuple(code for code in found if code.declarable)


async def _existing(client: TaricClient, codes: list[str], on: date) -> tuple[GoodsCode, ...]:
    answers = await asyncio.gather(*(client.describe(code, on) for code in codes))
    return tuple(answer for answer in answers if answer is not None)
