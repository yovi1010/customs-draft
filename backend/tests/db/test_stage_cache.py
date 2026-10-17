"""The stage cache: a company's provider calls are stored in stage_results and reused."""

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from docuai.accounts.service import create_company_with_admin
from docuai.core.recording import RecordingMode, recorded_call
from docuai.db.stage_cache import DbRecorder

PASSWORD = "a long enough test password"


async def test_a_cached_call_is_not_sent_again_and_stays_with_its_company(
    engine: AsyncEngine, db: AsyncSession
) -> None:
    a = await create_company_with_admin(db, company_name="A", username="a", password=PASSWORD)
    b = await create_company_with_admin(db, company_name="B", username="b", password=PASSWORD)
    sessions = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    calls: list[str] = []

    async def provider() -> dict[str, str]:
        calls.append("sent")
        return {"text": "COMMERCIAL INVOICE"}

    request = {"provider": "mistral", "file_sha256": "a" * 64, "pages": [1]}

    async def read(company_id: str) -> object:
        recorder = DbRecorder(sessions, company_id)
        return await recorded_call(
            recorder, RecordingMode.LIVE, kind="ocr", request=request, call=provider
        )

    assert await read(a.company_id) == await read(a.company_id) == {"text": "COMMERCIAL INVOICE"}
    assert calls == ["sent"]  # the second read came from the cache
    await read(b.company_id)
    assert calls == ["sent", "sent"]  # another company's cache is its own
