"""Build the pipeline's providers from settings. The only place adapters are chosen."""

from pathlib import Path

from docuai.checks.catalogue import load_tolerances
from docuai.core.recording import Recorder, RecordingMode
from docuai.core.settings import Settings
from docuai.db.engine import get_sessionmaker
from docuai.draft.precedence import load_precedence
from docuai.draft.template import load_template
from docuai.hs.recorded import RecordedKnowledge
from docuai.ingest.mistral_ocr import MistralOcr
from docuai.ingest.storage import LocalDiskStorage, Storage
from docuai.jobs.hs_knowledge import PostgresKnowledge
from docuai.jobs.pipeline import LlmRole, PipelineDeps
from docuai.llm.anthropic import AnthropicMessages
from docuai.llm.client import LlmClient
from docuai.llm.embeddings import LocalEmbedder
from docuai.llm.interface import LlmProvider
from docuai.llm.mistral import MistralChat
from docuai.llm.openai import OpenAiResponses
from docuai.reference.conditions import ConditionsClient
from docuai.reference.rates import RatesClient
from docuai.reference.supplementary import SupplementaryClient
from docuai.reference.taric import TaricClient


def build_deps(
    settings: Settings, *, recorder: Recorder, mode: RecordingMode, storage_root: Path
) -> PipelineDeps:
    """`recorder` is the call cache: corpus recordings (files) or the stage cache (db)."""
    return PipelineDeps(
        storage=LocalDiskStorage(storage_root),
        ocr=MistralOcr(
            api_key=settings.mistral_api_key,
            model=settings.ocr_model,
            base_url=settings.mistral_base_url,
            recorder=recorder,
            mode=mode,
        ),
        segment=llm_role(settings, settings.segment_model, recorder, mode),
        extract=llm_role(settings, settings.extract_model, recorder, mode),
        services=llm_role(settings, settings.services_model, recorder, mode),
        hs=llm_role(settings, settings.hs_model, recorder, mode),
        knowledge=knowledge(settings, recorder, mode),
        precedence=load_precedence(),
        tolerances=load_tolerances(),
        template=load_template(),
        taric=TaricClient(recorder=recorder, mode=mode),
        rates=RatesClient(recorder=recorder, mode=mode),
        supplementary=SupplementaryClient(recorder=recorder, mode=mode),
        conditions=ConditionsClient(recorder=recorder, mode=mode),
    )


def llm_role(settings: Settings, ref: str, recorder: Recorder, mode: RecordingMode) -> LlmRole:
    provider_name, _, model = ref.partition(":")
    provider: LlmProvider
    if provider_name == "mistral":
        provider = MistralChat(api_key=settings.mistral_api_key, base_url=settings.mistral_base_url)
    elif provider_name == "openai":
        provider = OpenAiResponses(
            api_key=settings.openai_api_key, base_url=settings.openai_base_url
        )
    elif provider_name == "anthropic":
        provider = AnthropicMessages(
            api_key=settings.anthropic_api_key, base_url=settings.anthropic_base_url
        )
    else:
        raise ValueError(f"unknown LLM provider {provider_name!r} in {ref!r}")
    return LlmRole(client=LlmClient(provider, recorder, mode), model=model)


def knowledge(settings: Settings, recorder: Recorder, mode: RecordingMode) -> RecordedKnowledge:
    """The HS knowledge store (Postgres), recorded; it is only opened for a live lookup."""
    store = PostgresKnowledge(get_sessionmaker(), LocalEmbedder(settings.hs_embedding_model))
    return RecordedKnowledge(
        store, recorder, mode, settings.hs_sources_off, retriever=store.retriever
    )


def build_storage(settings: Settings) -> Storage:
    return LocalDiskStorage(settings.storage_root)
