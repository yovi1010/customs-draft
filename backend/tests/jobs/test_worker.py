import asyncio

from docuai.jobs.worker import run


async def test_worker_heartbeats_until_stopped() -> None:
    stop = asyncio.Event()
    task = asyncio.create_task(run(stop, heartbeat_seconds=0.01))
    await asyncio.sleep(0.05)
    stop.set()
    beats = await asyncio.wait_for(task, timeout=1)
    assert beats >= 2


async def test_worker_stops_immediately_when_already_stopped() -> None:
    stop = asyncio.Event()
    stop.set()
    assert await run(stop) == 0
