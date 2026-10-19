"""A printed commodity code checked and completed against TARIC (no nomenclature download).

The web service can't list a code's children, so the likely ones are probed, cached like
every call. A level's codes mostly end in a round number: a CN8 code ends in "00" when
TARIC has no subdivision, otherwise in one of "10".."90"; an HS6 code's CN8 subheadings
and a heading's subheadings likewise. Some CN8 codes don't (2203 00 01, 1512 11 91), so a
6-digit code that was asked for is probed with every ending ("01".."99"): at most 90 more
calls, once per code. A heading's subheadings (and their CN8 codes) are probed with round
endings only: every ending there also offers codes whose TARIC text is their parent's
(9401 31 00 reads "Swivel seats with variable height adjustment", not "Of wood"), and
that cost more right answers than it found (docs/decisions/bakeoff-m1.md). A CN8 code's
TARIC subdivisions get every ending only when the round ones give nothing declarable.
A "00" child is the parent itself; it is followed only when there are no other children.
Exactly one declarable result completes the code; several are offered as candidates
(HS-02); a printed 10-digit code that isn't declarable is invalid (HS-01). A code whose
children are still missed stays incomplete, never guessed. The clean fix is importing the
TARIC nomenclature in bulk, so children and their texts are listed, not probed.
"""

import asyncio
from datetime import date

from docuai.draft.taric import CodeLookup, GoodsCode
from docuai.reference.taric import TaricClient

ROUND = tuple(f"{n}0" for n in range(1, 10))  # "10", "20", … "90"
EVERY = tuple(f"{n:02d}" for n in range(1, 100))  # "01" … "99"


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
        options = await _under_subheading(client, digits, on, EVERY)
    else:
        return CodeLookup(**base, status="not_found")
    if len(options) == 1:
        return CodeLookup(**base, status="completed", code=options[0].code, candidates=options)
    return CodeLookup(**base, status="ambiguous" if options else "not_found", candidates=options)


async def heading_codes(client: TaricClient, heading: str, on: date) -> tuple[GoodsCode, ...]:
    """The declarable codes under a 4-digit heading, through its probed subheadings."""
    subheadings = await _existing(client, [heading + s + "0000" for s in ROUND], on)
    if not subheadings:
        return await _under_subheading(client, heading + "00", on, EVERY)
    nested = await asyncio.gather(
        *(_under_subheading(client, s.code[:6], on, ROUND) for s in subheadings)
    )
    return tuple(code for group in nested for code in group)


async def _under_subheading(
    client: TaricClient, hs6: str, on: date, endings: tuple[str, ...]
) -> tuple[GoodsCode, ...]:
    cn8s = await _existing(client, [hs6 + s + "00" for s in endings], on)
    if not cn8s:
        return await _declarable_children(client, hs6 + "00", on)
    nested = await asyncio.gather(*(_declarable_children(client, g.code[:8], on) for g in cn8s))
    return tuple(code for group in nested for code in group)


async def _declarable_children(client: TaricClient, cn8: str, on: date) -> tuple[GoodsCode, ...]:
    first = await client.describe(cn8 + "00", on)
    if first is None:
        return ()
    if first.declarable:
        return (first,)
    found = await _existing(client, [cn8 + s for s in ROUND], on)
    if not any(code.declarable for code in found):
        found = await _existing(client, [cn8 + s for s in EVERY], on)
    return tuple(code for code in found if code.declarable)


async def _existing(client: TaricClient, codes: list[str], on: date) -> tuple[GoodsCode, ...]:
    answers = await asyncio.gather(*(client.describe(code, on) for code in codes))
    return tuple(answer for answer in answers if answer is not None)
