"""Packet events over LISTEN/NOTIFY: committed notifications reach the packet's listener."""

import asyncio

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from docuai.db.events import PacketEvent, listen, notify
from docuai.jobs.events import sse


async def test_a_committed_notification_reaches_only_its_packets_listener(
    engine: AsyncEngine,
) -> None:
    ready = asyncio.Event()
    events = listen(engine, company_id="co-1", packet_id="pkt-1", ready=ready)
    first = asyncio.create_task(anext(events))
    await asyncio.wait_for(ready.wait(), timeout=5)

    async with AsyncSession(engine) as db:  # rolled back: never heard
        await notify(db, company_id="co-1", packet_id="pkt-1", event="draft.updated")
        await db.rollback()
    async with AsyncSession(engine) as db:  # another company, another packet
        await notify(db, company_id="co-2", packet_id="pkt-1", event="draft.updated")
        await notify(db, company_id="co-1", packet_id="pkt-9", event="draft.updated")
        await db.commit()
    await asyncio.sleep(0.5)  # time for a wrongly delivered notification to arrive
    assert not first.done()
    async with AsyncSession(engine) as db:
        await notify(db, company_id="co-2", packet_id="pkt-1", event="draft.updated")
        await notify(db, company_id="co-1", packet_id="pkt-1", event="draft.updated")
        await db.commit()

    event = await asyncio.wait_for(first, timeout=5)
    assert event == PacketEvent(company_id="co-1", packet_id="pkt-1", event="draft.updated")
    await events.aclose()


def test_events_are_framed_for_server_sent_events() -> None:
    event = PacketEvent(company_id="co-1", packet_id="pkt-1", event="draft.updated")
    assert sse(event).startswith("event: draft.updated\ndata: {")
    assert sse(event).endswith("\n\n")
