"""Packet events over Postgres LISTEN/NOTIFY (ARCHITECTURE.md §8: the browser never polls).

``notify`` is sent inside the writing transaction, so listeners only hear about committed
data. ``listen`` holds one connection with a listener for as long as a browser follows a
packet, and yields that packet's events (company-scoped). Payloads are JSON.
"""

import asyncio
import json
from collections.abc import AsyncGenerator
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

CHANNEL = "packet_events"

type EventKind = Literal["draft.updated"]


class PacketEvent(BaseModel):
    model_config = ConfigDict(frozen=True)

    company_id: str
    packet_id: str
    event: EventKind


async def notify(db: AsyncSession, *, company_id: str, packet_id: str, event: EventKind) -> None:
    payload = PacketEvent(company_id=company_id, packet_id=packet_id, event=event)
    await db.execute(
        text("SELECT pg_notify(:channel, :payload)"),
        {"channel": CHANNEL, "payload": payload.model_dump_json()},
    )


async def listen(
    engine: AsyncEngine, *, company_id: str, packet_id: str, ready: asyncio.Event | None = None
) -> AsyncGenerator[PacketEvent]:
    """This packet's events until the consumer stops iterating (e.g. the browser leaves)."""
    queue: asyncio.Queue[PacketEvent] = asyncio.Queue()

    def received(_connection: object, _pid: int, _channel: str, payload: str) -> None:
        try:
            event = PacketEvent.model_validate(json.loads(payload))
        except (ValueError, ValidationError):
            return
        if event.company_id == company_id and event.packet_id == packet_id:
            queue.put_nowait(event)

    async with engine.connect() as connection:
        raw = await connection.get_raw_connection()
        driver = raw.driver_connection
        if driver is None:
            raise RuntimeError("no driver connection for LISTEN")
        await driver.add_listener(CHANNEL, received)
        if ready is not None:
            ready.set()
        try:
            while True:
                yield await queue.get()
        finally:
            await driver.remove_listener(CHANNEL, received)
