"""Ids: content hashes for content-addressed ids, and prefixed random ids for rows."""

import hashlib
import json
import uuid

from pydantic import JsonValue


def stable_sha256(payload: JsonValue) -> str:
    """SHA-256 of the canonical JSON form (sorted keys, no whitespace, ASCII)."""
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def new_id(prefix: str) -> str:
    """A random id with a type prefix, e.g. ``pkt-3f2a…`` (ARCHITECTURE.md §6)."""
    return f"{prefix}-{uuid.uuid4().hex[:20]}"
