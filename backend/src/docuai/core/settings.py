"""Application settings, read from the environment (prefix ``DOCUAI_``)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DOCUAI_", frozen=True)

    database_url: str = "postgresql+asyncpg://docuai:docuai@localhost:5432/docuai"
    session_cookie_name: str = "docuai_session"
    session_ttl_hours: int = 12


@lru_cache
def get_settings() -> Settings:
    return Settings()
