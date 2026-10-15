"""Deterministic content hashing for content-addressed ids."""

import hashlib
import json

from pydantic import JsonValue


def stable_sha256(payload: JsonValue) -> str:
    """SHA-256 of the canonical JSON form (sorted keys, no whitespace, ASCII)."""
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()
