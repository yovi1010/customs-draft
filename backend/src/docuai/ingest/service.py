"""Ingest stage, file level: store the bytes, read pages and the native text layer.

Pure apart from storage: the same bytes always give the same pages and line ids,
which is what makes the stage cacheable by sha256 (ARCHITECTURE.md §8).
"""

import asyncio

from docuai.ingest.models import IngestedFile, SourceFile
from docuai.ingest.pdf import TextLayerPolicy, UnreadableFileError, read_pages, sniff_media_type
from docuai.ingest.storage import Storage, content_key


async def ingest_file(
    data: bytes, filename: str, storage: Storage, policy: TextLayerPolicy | None = None
) -> IngestedFile:
    """Raises UnreadableFileError for anything that isn't a readable PDF, PNG or JPEG."""
    media_type = sniff_media_type(data)
    if media_type is None:
        raise UnreadableFileError(f"{filename}: not a PDF, PNG or JPEG")
    sha256, _ = content_key(data)
    file_id = f"file-{sha256[:24]}"
    pages = await asyncio.to_thread(
        read_pages, data, media_type, sha256=sha256, file_id=file_id, policy=policy
    )
    storage_key = await storage.put(data)
    return IngestedFile(
        file=SourceFile(
            file_id=file_id,
            sha256=sha256,
            filename=filename,
            media_type=media_type,
            size=len(data),
            storage_key=storage_key,
        ),
        pages=pages,
    )
