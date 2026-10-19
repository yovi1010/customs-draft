"""Local text embeddings for meaning search over the HS knowledge (ARCHITECTURE.md §10.1).

A multilingual sentence model run on this machine through fastembed (ONNX runtime): no
provider, no key, no cost per call. The model is downloaded once from Hugging Face on
first use and cached. Encoding is CPU-heavy, so it runs in a worker thread (rule 9).
The model's input is cut at its own length limit (128 tokens for MiniLM): the first part
of a ruling (its title and goods description) is what gets embedded.
"""

import asyncio
from collections.abc import Sequence
from threading import Lock

from fastembed import TextEmbedding

BATCH = 64


class LocalEmbedder:
    def __init__(self, model: str) -> None:
        self.model = model
        self._loaded: TextEmbedding | None = None
        self._lock = Lock()

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """One vector per text, in order."""
        if not texts:
            return []
        return await asyncio.to_thread(self._embed, list(texts))

    def _embed(self, texts: list[str]) -> list[list[float]]:
        with self._lock:  # one ONNX session; it already uses several threads
            if self._loaded is None:
                self._loaded = TextEmbedding(self.model)
            vectors = self._loaded.embed(texts, batch_size=BATCH)
            return [[float(x) for x in vector] for vector in vectors]
