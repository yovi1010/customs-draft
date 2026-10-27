"""Postgres-backed job queue (ARCHITECTURE.md §8): SKIP LOCKED claims, leases, heartbeats.

A claimed job holds a lease. The worker heartbeats to extend it; if the worker dies, the
lease expires and another worker re-claims the job. Failures retry with backoff until
``max_attempts``, then the job is marked failed. Nothing lives only in process memory.
"""

from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, JsonValue
from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from docuai.db.tables import Job

type Stage = Literal["process_packet", "extract_document"]
STAGES: tuple[Stage, ...] = ("process_packet", "extract_document")


class ClaimedJob(BaseModel):
    model_config = ConfigDict(frozen=True)

    job_id: int
    company_id: str
    packet_id: str | None
    stage: Stage
    attempts: int
    document_id: str | None = None  # extract_document: the document to read again
    doc_type: str | None = None  # extract_document: the type to read it as


async def enqueue(
    db: AsyncSession,
    *,
    company_id: str,
    stage: Stage,
    packet_id: str | None,
    payload: dict[str, JsonValue] | None = None,
) -> int:
    job = Job(company_id=company_id, packet_id=packet_id, stage=stage, payload=payload or {})
    db.add(job)
    await db.flush()
    return job.id


async def claim(db: AsyncSession, *, lease: timedelta) -> ClaimedJob | None:
    """Take the oldest runnable job (queued and due, or running with an expired lease)."""
    now = datetime.now(UTC)
    job = await db.scalar(
        select(Job)
        .where(
            or_(
                (Job.status == "queued") & (Job.run_after <= now),
                (Job.status == "running") & (Job.lease_until < now),
            )
        )
        .order_by(Job.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if job is None:
        return None
    stage = next((s for s in STAGES if s == job.stage), None)
    if stage is None:
        job.status = "failed"
        job.last_error = f"unknown stage {job.stage!r}"
        await db.commit()
        return None
    job.status = "running"
    job.attempts += 1
    job.lease_until = now + lease
    job.heartbeat_at = now
    await db.commit()
    document_id, doc_type = job.payload.get("document_id"), job.payload.get("doc_type")
    return ClaimedJob(
        job_id=job.id,
        company_id=job.company_id,
        packet_id=job.packet_id,
        stage=stage,
        attempts=job.attempts,
        document_id=document_id if isinstance(document_id, str) else None,
        doc_type=doc_type if isinstance(doc_type, str) else None,
    )


async def heartbeat(db: AsyncSession, job_id: int, *, lease: timedelta) -> None:
    now = datetime.now(UTC)
    await db.execute(
        update(Job)
        .where(Job.id == job_id, Job.status == "running")
        .values(heartbeat_at=now, lease_until=now + lease)
    )
    await db.commit()


async def complete(db: AsyncSession, job_id: int) -> None:
    await db.execute(update(Job).where(Job.id == job_id).values(status="done", lease_until=None))
    await db.commit()


async def fail(
    db: AsyncSession, job: ClaimedJob, error: str, *, max_attempts: int, retry_after: timedelta
) -> Literal["retry", "failed"]:
    final = job.attempts >= max_attempts
    await db.execute(
        update(Job)
        .where(Job.id == job.job_id)
        .values(
            status="failed" if final else "queued",
            last_error=error[:2000],
            lease_until=None,
            run_after=datetime.now(UTC) + retry_after,
        )
    )
    await db.commit()
    return "failed" if final else "retry"
