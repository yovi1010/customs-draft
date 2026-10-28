"""Application settings, read from the environment and ``.env`` (gitignored).

Provider API keys use their conventional names (MISTRAL_API_KEY …); everything else
is prefixed ``DOCUAI_``. Keys are SecretStr so they never end up in logs or reprs.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from docuai.core.recording import RecordingMode


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DOCUAI_", env_file=".env", extra="ignore", frozen=True
    )

    database_url: str = "postgresql+asyncpg://docuai:docuai@localhost:5432/docuai"
    session_cookie_name: str = "docuai_session"
    session_ttl_hours: int = 12
    # Browsers accept Secure cookies on http://localhost, so this stays on everywhere.
    secure_cookies: bool = True

    storage_root: Path = Path("data/files")
    # Where "Save as test case" writes draft corpus packets (ARCHITECTURE.md §10.2).
    corpus_root: Path = Path("corpus/packets")
    recording_mode: RecordingMode = RecordingMode.LIVE

    mistral_api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("MISTRAL_API_KEY", "DOCUAI_MISTRAL_API_KEY")
    )
    mistral_base_url: str = "https://api.mistral.ai/v1"
    openai_api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("OPENAI_API_KEY", "DOCUAI_OPENAI_API_KEY")
    )
    openai_base_url: str = "https://api.openai.com/v1"
    anthropic_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("ANTHROPIC_API_KEY", "DOCUAI_ANTHROPIC_API_KEY"),
    )
    anthropic_base_url: str = "https://api.anthropic.com"
    # LLM roles are "provider:model" (docs/decisions/bakeoff-m1.md).
    # The page reader for pages without a usable text layer (docs/decisions/ocr-comparison-m1.md).
    ocr_model: str = "anthropic:claude-haiku-5-5"
    segment_model: str = "mistral:mistral-medium-latest"
    extract_model: str = "mistral:mistral-large-latest"
    # Service invoices (extract_services.v1). Provisional: the only model with credits when
    # it was built (docs/decisions/service-invoices.md); compare on the corpus later.
    services_model: str = "anthropic:claude-haiku-5-5"

    # Provisional: the only HS model measured so far (docs/decisions/bakeoff-m1.md).
    hs_model: str = "anthropic:claude-haiku-5-5"
    # Knowledge sources the HS suggester doesn't see, e.g. ["wco_note"] (§17.2).
    hs_sources_off: frozenset[str] = frozenset()
    # Local multilingual model for meaning search (llm/embeddings.py); its size is fixed by
    # migration 0006, so another model with another size needs a new migration.
    hs_embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

    @field_validator("ocr_model", "segment_model", "extract_model", "services_model", "hs_model")
    @classmethod
    def _provider_and_model(cls, value: str) -> str:
        provider, _, model = value.partition(":")
        if not provider or not model:
            raise ValueError(f"expected 'provider:model', got {value!r}")
        return value

    @field_validator("extract_model")
    @classmethod
    def _extract_model_takes_the_invoice_schema(cls, value: str) -> str:
        """Refused at start-up, not on every invoice: Anthropic compiles a structured-output
        schema into a grammar, and the invoice schema is over its size limit ("The compiled
        grammar is too large", extract/schemas/invoice.py), so every invoice would fail and
        the draft would have no goods lines. Service invoices (services_model) and HS
        suggestions (hs_model) fit and may use Anthropic."""
        if value.partition(":")[0] == "anthropic":
            raise ValueError(
                "extract_model can't be an Anthropic model: the invoice schema is over "
                "Anthropic's structured-output grammar limit (extract/schemas/invoice.py). "
                "Use the decided mistral:mistral-large-latest, or shrink the schema first."
            )
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
