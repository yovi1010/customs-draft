"""Settings refuse model choices that can't work, at start-up rather than per document."""

import pytest
from pydantic import ValidationError

from docuai.core.settings import Settings


def test_an_anthropic_extract_model_is_refused_with_the_reason() -> None:
    with pytest.raises(ValidationError, match="grammar limit"):
        Settings(extract_model="anthropic:claude-haiku-5-5")


def test_the_decided_models_and_anthropic_for_services_and_hs_are_accepted() -> None:
    settings = Settings(
        extract_model="mistral:mistral-large-latest",
        services_model="anthropic:claude-haiku-5-5",
        hs_model="anthropic:claude-haiku-5-5",
    )
    assert settings.extract_model == "mistral:mistral-large-latest"
