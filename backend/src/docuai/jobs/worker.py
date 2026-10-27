"""The job worker process: `python -m docuai.jobs.worker` (ARCHITECTURE.md §8).

One async process. It claims a job, heartbeats its lease while working, and completes or
fails it. Timeouts are derived: the job may run as long as the pipeline's provider calls
can take (RetryPolicy.total_timeout_s per call), never shorter.
"""

import asyncio
import contextlib
import logging
import signal
from collections.abc import Awaitable, Callable
from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from docuai.core.settings import get_settings
from docuai.db.engine import get_sessionmaker
from docuai.db.stage_cache import DbRecorder
from docuai.jobs.pipeline import PipelineDeps
from docuai.jobs.process import mark_failed, process_packet
from docuai.jobs.providers import build_deps
from docuai.jobs.queue import ClaimedJob, claim, complete, fail, heartbeat
from docuai.jobs.reextract import mark_document_failed, reextract_document

logger = logging.getLogger("docuai.worker")

POLL_SECONDS = 2.0
LEASE = timedelta(seconds=60)
HEARTBEAT_SECONDS = 20.0
MAX_ATTEMPTS = 3

type Handler = Callable[[AsyncSession, ClaimedJob], Awaitable[None]]


async def run(
    stop: asyncio.Event,
    sessions: async_sessionmaker[AsyncSession],
    handle: Handler,
    *,
    poll_seconds: float = POLL_SECONDS,
    heartbeat_seconds: float = HEARTBEAT_SECONDS,
) -> int:
    """Process jobs until ``stop`` is set; returns how many jobs were handled."""
    handled = 0
    while not stop.is_set():
        async with sessions() as db:
            job = await claim(db, lease=LEASE)
        if job is None:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=poll_seconds)
            continue
        handled += 1
        await _work(job, sessions, handle, heartbeat_seconds)
    logger.info("worker stopped after %d jobs", handled)
    return handled


async def _work(
    job: ClaimedJob,
    sessions: async_sessionmaker[AsyncSession],
    handle: Handler,
    heartbeat_seconds: float,
) -> None:
    async def keep_alive() -> None:
        while True:
            await asyncio.sleep(heartbeat_seconds)
            async with sessions() as db:
                await heartbeat(db, job.job_id, lease=LEASE)

    beats = asyncio.create_task(keep_alive())
    try:
        async with sessions() as db:
            await handle(db, job)
        async with sessions() as db:
            await complete(db, job.job_id)
        logger.info("job %d (%s) done", job.job_id, job.stage)
    except Exception as exc:  # any failure is recorded on the job, never lost
        error = f"{type(exc).__name__}: {exc}"
        async with sessions() as db:
            outcome = await fail(
                db, job, error, max_attempts=MAX_ATTEMPTS,
                retry_after=timedelta(seconds=30 * job.attempts),
            )  # fmt: skip
        logger.warning("job %d failed (%s): %s", job.job_id, outcome, exc)
        if outcome == "failed":  # the user must not wait forever
            async with sessions() as db:
                await give_up(db, job, error)
    finally:
        beats.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await beats


async def run_job(db: AsyncSession, deps: PipelineDeps, job: ClaimedJob) -> None:
    """Run one claimed job's stage."""
    if job.packet_id is None:
        return
    if job.stage == "process_packet":
        await process_packet(db, deps, company_id=job.company_id, packet_id=job.packet_id)
    elif job.document_id is not None and job.doc_type is not None:
        await reextract_document(
            db, deps, company_id=job.company_id, packet_id=job.packet_id,
            document_id=job.document_id, doc_type=job.doc_type,
        )  # fmt: skip


async def give_up(db: AsyncSession, job: ClaimedJob, error: str) -> None:
    """A job failed for good: what it was reading is marked failed, with the reason."""
    if job.packet_id is None:
        return
    if job.stage == "process_packet":
        await mark_failed(db, company_id=job.company_id, packet_id=job.packet_id, error=error)
    elif job.document_id is not None:
        await mark_document_failed(
            db, company_id=job.company_id, packet_id=job.packet_id,
            document_id=job.document_id, error=error,
        )  # fmt: skip


async def _main() -> None:
    settings = get_settings()
    sessions = get_sessionmaker()

    async def handle(db: AsyncSession, job: ClaimedJob) -> None:
        deps = build_deps(
            settings,
            recorder=DbRecorder(sessions, job.company_id),  # the company's stage cache (§8)
            mode=settings.recording_mode,
            storage_root=settings.storage_root,
        )
        await run_job(db, deps, job)

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        # Windows has no signal handlers on the loop; Ctrl+C raises KeyboardInterrupt there.
        with contextlib.suppress(NotImplementedError):
            loop.add_signal_handler(sig, stop.set)
    await run(stop, sessions, handle)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    try:
        asyncio.run(_main())
    except KeyboardInterrupt:
        logger.info("worker interrupted")


if __name__ == "__main__":
    main()
