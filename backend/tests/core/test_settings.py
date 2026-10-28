"""Settings refuse model choices that can't work, at start-up rather than per document."""

import pytest
from pydantic import ValidationError

from docuai.core.settings import Settings


def test_a_role_without_a_provider_is_refused() -> None:
    with pytest.raises(ValidationError, match="provider:model"):
        Settings(extract_model="claude-haiku-5-5")


def test_any_provider_may_extract_invoices() -> None:
    """The Anthropic adapter sends the schema in the prompt, not as a grammar, so the invoice
    schema's size no longer rules Claude out (llm/anthropic.py)."""
    settings = Settings(
        extract_model="anthropic:claude-haiku-5-5",
        services_model="anthropic:claude-haiku-5-5",
        hs_model="anthropic:claude-haiku-5-5",
    )
    assert settings.extract_model == "anthropic:claude-haiku-5-5"
