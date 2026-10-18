"""Load the corpus recordings into a company's call cache, so trying the app costs nothing.

The app caches every OCR, LLM, TARIC and ECB answer per company in ``stage_results``,
under the same key as the corpus recordings. After this, dropping the files of a corpus
packet (development or synthetic, never holdout) in the app is answered from the cache:
no provider call is made. Files that aren't in the corpus still go to the providers.

    uv run poe seed-cache                  # the only company in the database
    uv run poe seed-cache --company "Dev"  # a company by name
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

from sqlalchemy import select

from docuai.core.recording import CallRecord
from docuai.db.engine import get_sessionmaker
from docuai.db.stage_cache import DbRecorder
from docuai.db.tables import Company

ROOT = Path(__file__).resolve().parent.parent
PACKET_DIRS = (ROOT / "corpus" / "packets", ROOT / "corpus" / "synthetic" / "packets")


def recordings() -> list[Path]:
    found = []
    for packets in PACKET_DIRS:
        for packet in sorted(p for p in packets.iterdir() if p.is_dir()):
            expected = packet / "expected.json"
            split = (
                json.loads(expected.read_text("utf-8")).get("split") if expected.is_file() else None
            )
            if split == "holdout":
                continue  # holdout answers never feed anything (docs/test-packets.md)
            found += sorted((packet / "recordings").glob("*/*.json"))
    return found


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--company", help="company name (default: the only company)")
    args = parser.parse_args()
    sessions = get_sessionmaker()
    async with sessions() as db:
        query = select(Company)
        if args.company:
            query = query.where(Company.name == args.company)
        companies = list(await db.scalars(query))
    if len(companies) != 1:
        names = ", ".join(c.name for c in companies) or "none"
        print(f"need exactly one company, found: {names}; pass --company", file=sys.stderr)
        return 1
    recorder = DbRecorder(sessions, companies[0].id)
    files = recordings()
    for path in files:
        await recorder.put(CallRecord.model_validate_json(path.read_text("utf-8")))
    print(f"{len(files)} recorded answers loaded for company {companies[0].name!r}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
