"""File storage behind an interface: local disk in v1, S3-compatible later (§12).

Keys are content addresses (``sha256/<hex>``), so storing the same bytes twice is a
no-op and files are deduplicated across packets.
"""

import asyncio
import hashlib
from pathlib import Path, PurePosixPath
from typing import Protocol


def content_key(data: bytes) -> tuple[str, str]:
    """Return (sha256 hex, storage key) for the bytes."""
    digest = hashlib.sha256(data).hexdigest()
    return digest, f"sha256/{digest[:2]}/{digest}"


class Storage(Protocol):
    async def put(self, data: bytes) -> str:
        """Store the bytes; return their storage key."""
        ...

    async def get(self, key: str) -> bytes: ...

    async def exists(self, key: str) -> bool: ...


class LocalDiskStorage:
    """Content-addressed files under one root directory."""

    def __init__(self, root: Path) -> None:
        self._root = root

    def _path(self, key: str) -> Path:
        # Checked lexically: resolve() asks the filesystem, and on Windows it can return
        # another spelling of the path while a parallel put() is replacing the file.
        path = PurePosixPath(key)
        if (
            not path.parts
            or path.is_absolute()
            or any(part in (".", "..") or "\\" in part or ":" in part for part in path.parts)
        ):
            raise ValueError(f"storage key escapes the root: {key}")
        return self._root.joinpath(*path.parts)

    async def put(self, data: bytes) -> str:
        _, key = content_key(data)
        path = self._path(key)
        if not path.exists():
            await asyncio.to_thread(_write_atomically, path, data)
        return key

    async def get(self, key: str) -> bytes:
        return await asyncio.to_thread(self._path(key).read_bytes)

    async def exists(self, key: str) -> bool:
        return self._path(key).is_file()


def _write_atomically(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".part")
    temporary.write_bytes(data)
    temporary.replace(path)
