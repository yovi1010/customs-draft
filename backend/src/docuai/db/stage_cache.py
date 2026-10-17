"""The stage cache (ARCHITECTURE.md §8): provider calls stored in ``stage_results``.

A ``Recorder`` (core/recording.py) backed by the database instead of files, one per
company. Every OCR and LLM call is keyed by everything that determines its answer
(file hash, model, prompt and schema hashes, parameters), so the same file read with the
same versions is never sent to a provider twice, across packets, jobs and restarts.
Writes commit on their own session: a cached answer survives a job that fails later.
"""

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from docuai.core.recording import CallRecord
from docuai.db.tables import StageResult

VERSION = "call.v1"  # the record format; the call's own versions are part of its key


class DbRecorder:
    def __init__(self, sessions: async_sessionmaker[AsyncSession], company_id: str) -> None:
        self._sessions = sessions
        self._company_id = company_id

    async def get(self, kind: str, key: str) -> CallRecord | None:
        async with self._sessions() as db:
            output = await db.scalar(
                select(StageResult.output).where(
                    StageResult.company_id == self._company_id,
                    StageResult.stage == kind,
                    StageResult.input_hash == key,
                    StageResult.version == VERSION,
                )
            )
        return CallRecord.model_validate(output) if output is not None else None

    async def put(self, record: CallRecord) -> None:
        async with self._sessions() as db:
            await db.execute(
                insert(StageResult)
                .values(
                    company_id=self._company_id,
                    stage=record.kind,
                    input_hash=record.key,
                    version=VERSION,
                    output=record.model_dump(mode="json"),
                )
                .on_conflict_do_nothing(
                    index_elements=["company_id", "stage", "input_hash", "version"]
                )
            )
            await db.commit()
