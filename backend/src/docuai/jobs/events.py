"""Server-sent events for one packet (ARCHITECTURE.md §8): what the events route streams."""

import asyncio
import contextlib
from collections.abc import AsyncIterator

from docuai.db.engine import get_engine
from docuai.db.events import PacketEvent, listen

KEEP_ALIVE_SECONDS = 15.0  # a comment line, so proxies don't close an idle stream


def sse(event: PacketEvent) -> str:
    return f"event: {event.event}\ndata: {event.model_dump_json()}\n\n"


async def packet_event_stream(
    company_id: str, packet_id: str, *, keep_alive: float = KEEP_ALIVE_SECONDS
) -> AsyncIterator[str]:
    events = listen(get_engine(), company_id=company_id, packet_id=packet_id)
    yield ": connected\n\n"
    try:
        while True:
            try:
                event = await asyncio.wait_for(anext(events), timeout=keep_alive)
            except TimeoutError:
                yield ": keep-alive\n\n"
                continue
            yield sse(event)
    finally:
        with contextlib.suppress(Exception):
            await events.aclose()
