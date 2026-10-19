"""Fill hs_passages.embedding with the local model (ARCHITECTURE.md §10.1, migration 0006).

Embeds every passage that has no vector yet, in batches, and commits each batch, so a
stopped run resumes where it ended. Run it after `poe hs-import` (a re-imported source
comes back without vectors). On a laptop CPU the 318k passages take about two hours.

    uv run poe hs-embed
    uv run poe hs-embed --limit 2000      # a quick partial run
"""

import argparse
import asyncio
import sys
import time

from docuai.core.settings import get_settings
from docuai.db.engine import get_sessionmaker
from docuai.jobs.hs_knowledge import PostgresKnowledge
from docuai.llm.embeddings import LocalEmbedder

BATCH = 512


async def embed_all(limit: int | None) -> int:
    embedder = LocalEmbedder(get_settings().hs_embedding_model)
    store = PostgresKnowledge(get_sessionmaker())
    done, started = 0, time.perf_counter()
    while limit is None or done < limit:
        size = BATCH if limit is None else min(BATCH, limit - done)
        pending = await store.without_embedding(size)
        if not pending:
            break
        vectors = await embedder.embed([text for _, text in pending])
        await store.set_embeddings(
            [(pid, vec) for (pid, _), vec in zip(pending, vectors, strict=True)]
        )
        done += len(pending)
        rate = done / (time.perf_counter() - started)
        print(f"embedded {done} passages ({rate:.0f}/s)", flush=True)
    return done


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="hs-embed")
    parser.add_argument("--limit", type=int, help="stop after this many passages")
    args = parser.parse_args(argv)
    done = asyncio.run(embed_all(args.limit))
    print(f"hs-embed: {done} passages embedded")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
