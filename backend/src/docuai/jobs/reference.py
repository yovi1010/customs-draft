"""The reference stage (ARCHITECTURE.md §8): TARIC answers for the lines' commodity codes.

Every code on the lines (chosen values and candidates, so a code the user typed is checked
too) is looked up on the declaration date; the answers go into the projection as
``code_lookups``. Lookups go through the call cache, so a repeat costs nothing. A lookup
that can't be made (service down, no recording) is left out: the draft then shows the
code as printed, without HS findings, rather than failing.
"""

import asyncio
import logging
from datetime import date

from docuai.core.recording import RecordingMissingError
from docuai.core.retry import ProviderError
from docuai.draft.model import DraftState
from docuai.draft.taric import CodeLookup
from docuai.reference.completion import lookup_code
from docuai.reference.taric import TaricClient

logger = logging.getLogger(__name__)


def codes_on_lines(state: DraftState) -> tuple[str, ...]:
    found: dict[str, None] = {}
    for line in state.draft.lines:
        field = line.fields.get("commodity_code")
        if field is None:
            continue
        values = [field.value, *(c.value for c in field.decision.candidates)]
        for value in values:
            digits = "".join(ch for ch in str(value or "") if ch.isdigit())
            if len(digits) >= 6:
                found[digits] = None
    return tuple(found)


async def code_lookups(client: TaricClient, state: DraftState, on: date) -> tuple[CodeLookup, ...]:
    async def one(code: str) -> CodeLookup | None:
        try:
            return await lookup_code(client, code, on)
        except (ProviderError, RecordingMissingError) as exc:
            logger.warning("TARIC lookup for %s on %s failed: %s", code, on, exc)
            return None

    answers = await asyncio.gather(*(one(code) for code in codes_on_lines(state)))
    return tuple(answer for answer in answers if answer is not None)
