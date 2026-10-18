"""Record and replay of external calls (OCR, LLM) at the provider interface (ARCHITECTURE.md §10).

Every call is keyed by a hash of everything that determines its answer (provider,
model, prompt/schema hashes, input hash, options). In ``live`` mode the call is made
and its raw response stored; in ``replay`` mode the stored response is returned and
a missing recording is an error, never a silent live call. Determinism comes from
replay, not from temperature=0.
"""

import asyncio
import json
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict, JsonValue

from docuai.core.ids import stable_sha256


class RecordingMode(StrEnum):
    LIVE = "live"  # call the provider and store the response
    REPLAY = "replay"  # only stored responses; a miss raises RecordingMissingError


class RecordingMissingError(LookupError):
    """Replay mode and no recording for this exact call: re-record with a live run."""


class CallRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: str  # "ocr", "llm"
    key: str
    request: JsonValue  # what identifies the call, without secrets or document bytes
    response: JsonValue
    recorded_at: datetime


class Recorder(Protocol):
    async def get(self, kind: str, key: str) -> CallRecord | None: ...

    async def put(self, record: CallRecord) -> None: ...


class FileRecorder:
    """One JSON file per call: ``root/<kind>/<key>.json`` (e.g. a corpus packet's recordings/)."""

    def __init__(self, root: Path) -> None:
        self._root = root

    def _path(self, kind: str, key: str) -> Path:
        return self._root / kind / f"{key}.json"

    async def get(self, kind: str, key: str) -> CallRecord | None:
        path = self._path(kind, key)
        if not path.is_file():
            return None
        text = await asyncio.to_thread(path.read_text, encoding="utf-8")
        return CallRecord.model_validate_json(text)

    async def put(self, record: CallRecord) -> None:
        path = self._path(record.kind, record.key)
        text = json.dumps(record.model_dump(mode="json"), ensure_ascii=False, indent=1)
        await asyncio.to_thread(_write, path, text)


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline=chr(10))


def call_key(identity: JsonValue) -> str:
    return stable_sha256(identity)


async def recorded_call(
    recorder: Recorder,
    mode: RecordingMode,
    *,
    kind: str,
    request: JsonValue,
    call: Callable[[], Awaitable[JsonValue]],
) -> JsonValue:
    """Return the stored response for ``request``, or make and store the call (live mode)."""
    key = call_key({"kind": kind, "request": request})
    stored = await recorder.get(kind, key)
    if stored is not None:
        return stored.response
    if mode is RecordingMode.REPLAY:
        raise RecordingMissingError(f"no {kind} recording {key}; run once in live mode")
    response = await call()
    await recorder.put(
        CallRecord(
            kind=kind, key=key, request=request, response=response, recorded_at=datetime.now(UTC)
        )
    )
    return response
