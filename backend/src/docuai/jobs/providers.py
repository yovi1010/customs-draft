"""Build the pipeline's providers from settings. The only place adapters are chosen."""

from pathlib import Path

from docuai.checks.catalogue import load_tolerances
from docuai.core.recording import FileRecorder, RecordingMode
from docuai.core.settings import Settings
from docuai.draft.precedence import load_precedence
from docuai.ingest.mistral_ocr import MistralOcr
from docuai.ingest.storage import LocalDiskStorage, Storage
from docuai.jobs.pipeline import PipelineDeps
from docuai.llm.client import LlmClient
from docuai.llm.mistral import MistralChat


def build_deps(
    settings: Settings, *, recordings: Path, mode: RecordingMode, storage_root: Path
) -> PipelineDeps:
    recorder = FileRecorder(recordings)
    return PipelineDeps(
        storage=LocalDiskStorage(storage_root),
        ocr=MistralOcr(
            api_key=settings.mistral_api_key,
            model=settings.ocr_model,
            base_url=settings.mistral_base_url,
            recorder=recorder,
            mode=mode,
        ),
        llm=LlmClient(
            MistralChat(api_key=settings.mistral_api_key, base_url=settings.mistral_base_url),
            recorder,
            mode,
        ),
        segment_model=settings.segment_model,
        extract_model=settings.extract_model,
        precedence=load_precedence(),
        tolerances=load_tolerances(),
    )


def build_storage(settings: Settings) -> Storage:
    return LocalDiskStorage(settings.storage_root)
