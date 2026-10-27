"""The app the end-to-end smoke test drives (frontend/smoke, `uv run poe web-smoke`).

Playwright starts this as a web server and stops it after the run. It prepares a database
of its own (dropped and created again on every run; the dev database is never touched),
migrates it, creates one company with an admin, and loads one synthetic corpus packet's
recordings into that company's call cache. Then it runs the API and the worker in replay
mode: every OCR and LLM answer comes from the cache, and a missing one is an error, never a
provider call. The provider endpoints point at a closed local port on top of that.

Only the packet's LLM recordings are committed (.gitignore). TARIC, XI and HS knowledge
answers that aren't recorded are left out, as in the app (jobs/reference.py, hs_stage.py):
the draft still has its lines, and the BG415A file is produced with its gaps.

    DOCUAI_SMOKE_USERNAME=… DOCUAI_SMOKE_PASSWORD=… uv run python -m tools.e2e_stack --port 8100
"""

import argparse
import asyncio
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from docuai.accounts.service import create_company_with_admin
from docuai.core.recording import CallRecord
from docuai.db.engine import get_engine, get_sessionmaker
from docuai.db.stage_cache import DbRecorder

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
PACKET = ROOT / "corpus" / "synthetic" / "packets" / "syn-basic-fca"
DEFAULT_URL = "postgresql+asyncpg://docuai:docuai@localhost:5432/docuai_e2e"
# Nothing listens here: a call that should have been replayed fails at once.
CLOSED = "http://127.0.0.1:9"


async def recreate_database(url: str) -> None:
    parsed = make_url(url)
    name = parsed.database or ""
    if not name.endswith("_e2e"):  # this drops the database: never the dev or test one
        raise SystemExit(f"the smoke database must be named *_e2e, got {name!r}")
    admin = create_async_engine(parsed.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        async with admin.connect() as connection:
            await connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
            await connection.execute(text(f'CREATE DATABASE "{name}"'))
    finally:
        await admin.dispose()


def migrate() -> None:
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "migrations"))
    command.upgrade(config, "head")


async def seed(username: str, password: str) -> int:
    """One company and its admin, and the packet's recordings in its call cache."""
    sessions = get_sessionmaker()
    async with sessions() as db:
        user = await create_company_with_admin(
            db, company_name="Smoke test", username=username, password=password
        )
    recorder = DbRecorder(sessions, user.company_id)
    files = sorted((PACKET / "recordings").glob("*/*.json"))
    for path in files:
        await recorder.put(CallRecord.model_validate_json(path.read_text("utf-8")))
    await get_engine().dispose()
    return len(files)


def app_environment(url: str, scratch: Path) -> dict[str, str]:
    return os.environ | {
        "DOCUAI_DATABASE_URL": url,
        "DOCUAI_RECORDING_MODE": "replay",
        "DOCUAI_STORAGE_ROOT": str(scratch / "files"),
        "DOCUAI_CORPUS_ROOT": str(scratch / "corpus"),
        "MISTRAL_API_KEY": "",
        "OPENAI_API_KEY": "",
        "ANTHROPIC_API_KEY": "",
        "DOCUAI_MISTRAL_BASE_URL": CLOSED,
        "DOCUAI_OPENAI_BASE_URL": CLOSED,
        "DOCUAI_ANTHROPIC_BASE_URL": CLOSED,
    }


def serve(port: int, env: dict[str, str]) -> int:
    """Run the API and the worker until one of them stops or this process is stopped."""
    api = [sys.executable, "-m", "uvicorn", "docuai.api.app:app", "--port", str(port)]
    worker = [sys.executable, "-m", "docuai.jobs.worker"]
    children = [subprocess.Popen(args, cwd=ROOT, env=env) for args in (api, worker)]
    try:
        while all(child.poll() is None for child in children):
            try:
                children[0].wait(timeout=1)
            except subprocess.TimeoutExpired:
                continue
        return next(child.returncode for child in children if child.returncode is not None)
    finally:
        for child in children:
            if child.poll() is None:
                child.terminate()
        for child in children:
            child.wait(timeout=10)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8100, help="API port")
    args = parser.parse_args()
    username = os.environ.get("DOCUAI_SMOKE_USERNAME", "")
    password = os.environ.get("DOCUAI_SMOKE_PASSWORD", "")
    if not username or not password:
        print("set DOCUAI_SMOKE_USERNAME and DOCUAI_SMOKE_PASSWORD", file=sys.stderr)
        return 2
    url = os.environ.get("DOCUAI_E2E_DATABASE_URL", DEFAULT_URL)
    scratch = Path(tempfile.mkdtemp(prefix="docuai-e2e-"))
    env = app_environment(url, scratch)
    os.environ.update(env)  # read lazily (get_settings): this process seeds the app's database
    try:
        asyncio.run(recreate_database(url))
        migrate()
        loaded = asyncio.run(seed(username, password))
        print(f"smoke database ready, {loaded} recorded answers loaded", flush=True)
        return serve(args.port, env)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
