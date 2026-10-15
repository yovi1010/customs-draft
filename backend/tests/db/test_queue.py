"""Job queue and worker against Postgres (`uv run poe test-db`)."""

import asyncio
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from docuai.accounts.service import create_company_with_admin
from docuai.db.tables import Job
from docuai.jobs.queue import ClaimedJob, claim, complete, enqueue, fail
from docuai.jobs.worker import run

LEASE = timedelta(seconds=60)


async def company(db: AsyncSession) -> str:
    admin = await create_company_with_admin(db, company_name="A", username="b", password="x" * 12)
    return admin.company_id


async def test_claim_complete_and_nothing_left(db: AsyncSession) -> None:
    company_id = await company(db)
    job_id = await enqueue(db, company_id=company_id, stage="process_packet", packet_id=None)
    await db.commit()
    job = await claim(db, lease=LEASE)
    assert job is not None
    assert (job.job_id, job.attempts) == (job_id, 1)
    assert await claim(db, lease=LEASE) is None  # running with a live lease
    await complete(db, job_id)
    assert await db.scalar(select(Job.status).where(Job.id == job_id)) == "done"


async def test_concurrent_workers_never_claim_the_same_job(engine: AsyncEngine) -> None:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    async with sessions() as db:
        company_id = await company(db)
        for _ in range(5):
            await enqueue(db, company_id=company_id, stage="process_packet", packet_id=None)
        await db.commit()

    async def worker() -> list[int]:
        taken = []
        while True:
            async with sessions() as db:
                job = await claim(db, lease=LEASE)
            if job is None:
                return taken
            taken.append(job.job_id)

    results = await asyncio.gather(worker(), worker(), worker())
    claimed = [job for taken in results for job in taken]
    assert sorted(claimed) == sorted(set(claimed))
    assert len(claimed) == 5


async def test_an_expired_lease_is_reclaimed(db: AsyncSession) -> None:
    company_id = await company(db)
    await enqueue(db, company_id=company_id, stage="process_packet", packet_id=None)
    await db.commit()
    first = await claim(db, lease=LEASE)
    assert first is not None
    await db.execute(update(Job).values(lease_until=Job.lease_until - timedelta(minutes=5)))
    await db.commit()
    again = await claim(db, lease=LEASE)
    assert again is not None
    assert (again.job_id, again.attempts) == (first.job_id, 2)


async def test_failures_retry_then_fail(db: AsyncSession) -> None:
    company_id = await company(db)
    await enqueue(db, company_id=company_id, stage="process_packet", packet_id=None)
    await db.commit()
    job = await claim(db, lease=LEASE)
    assert job is not None
    assert await fail(db, job, "boom", max_attempts=2, retry_after=timedelta(0)) == "retry"
    job = await claim(db, lease=LEASE)
    assert job is not None
    assert await fail(db, job, "boom again", max_attempts=2, retry_after=timedelta(0)) == "failed"
    row = await db.scalar(select(Job))
    assert row is not None
    assert (row.status, row.last_error) == ("failed", "boom again")


async def test_worker_runs_jobs_and_records_errors(engine: AsyncEngine) -> None:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    async with sessions() as db:
        company_id = await company(db)
        good = await enqueue(db, company_id=company_id, stage="process_packet", packet_id=None)
        bad = await enqueue(db, company_id=company_id, stage="process_packet", packet_id=None)
        await db.commit()
    stop = asyncio.Event()
    seen: list[int] = []

    async def handle(db: AsyncSession, job: ClaimedJob) -> None:
        seen.append(job.job_id)
        if job.job_id == bad:
            raise RuntimeError("provider down")
        if len(seen) >= 2:
            stop.set()

    async def stop_soon() -> None:
        await asyncio.sleep(2)
        stop.set()

    handled, _ = await asyncio.gather(
        run(stop, sessions, handle, poll_seconds=0.05, heartbeat_seconds=0.05), stop_soon()
    )
    assert handled >= 2
    async with sessions() as db:
        statuses = dict((await db.execute(select(Job.id, Job.status))).tuples().all())
        error = await db.scalar(select(Job.last_error).where(Job.id == bad))
    assert statuses[good] == "done"
    assert statuses[bad] == "queued"  # retried later, not lost
    assert error == "RuntimeError: provider down"
