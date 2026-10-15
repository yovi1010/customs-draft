"""The job worker process: `python -m docuai.jobs.worker`.

M0: an empty loop that only heartbeats. M1 adds claiming jobs from the Postgres
queue (FOR UPDATE SKIP LOCKED, lease + heartbeat), per ARCHITECTURE.md §8.
"""

import asyncio
import contextlib
import logging
import signal

logger = logging.getLogger("docuai.worker")

HEARTBEAT_SECONDS = 30.0


async def run(stop: asyncio.Event, heartbeat_seconds: float = HEARTBEAT_SECONDS) -> int:
    """Loop until ``stop`` is set; returns the number of heartbeats."""
    beats = 0
    while not stop.is_set():
        beats += 1
        logger.info("worker idle (heartbeat %d)", beats)
        try:
            await asyncio.wait_for(stop.wait(), timeout=heartbeat_seconds)
        except TimeoutError:
            continue
    logger.info("worker stopped")
    return beats


async def _main() -> None:
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        # Windows has no signal handlers on the loop; Ctrl+C raises KeyboardInterrupt there.
        with contextlib.suppress(NotImplementedError):
            loop.add_signal_handler(sig, stop.set)
    await run(stop)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    try:
        asyncio.run(_main())
    except KeyboardInterrupt:
        logger.info("worker interrupted")


if __name__ == "__main__":
    main()
