"""The one LLM provider interface (ARCHITECTURE.md §10): structured outputs only.

A request names its model and every generation parameter explicitly. An adapter that
doesn't support a parameter raises UnsupportedParameterError instead of dropping it
(the old app silently dropped ``temperature`` for some models).
"""

from decimal import Decimal
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, JsonValue

type Effort = Literal["low", "medium", "high", "xhigh", "max"]


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class TextPart(_Frozen):
    type: Literal["text"] = "text"
    text: str


class ImagePart(_Frozen):
    """A page image. ``sha256`` identifies it in the call key; the bytes are sent, not stored."""

    type: Literal["image"] = "image"
    media_type: Literal["image/png", "image/jpeg"]
    data_base64: str = Field(repr=False)
    sha256: str


type Part = TextPart | ImagePart


class GenerationParams(_Frozen):
    max_output_tokens: int = Field(gt=0)
    temperature: Decimal | None = None
    seed: int | None = None
    effort: Effort | None = None  # how hard the model thinks (Anthropic only)

    def set_names(self) -> frozenset[str]:
        return frozenset(name for name, value in self if value is not None)


class LlmRequest(_Frozen):
    model: str
    system: str
    user: tuple[Part, ...]
    schema_name: str
    json_schema: dict[str, JsonValue]
    params: GenerationParams


class Usage(_Frozen):
    input_tokens: int = 0
    output_tokens: int = 0


class LlmCompletion(_Frozen):
    """The provider's answer: the JSON text it produced, before validation."""

    text: str
    usage: Usage
    finish_reason: str | None = None


class UnsupportedParameterError(ValueError):
    pass


class StructuredOutputError(ValueError):
    """The answer is not valid JSON for the schema. It is reported, never repaired."""


class LlmProvider(Protocol):
    name: str
    supported_params: frozenset[str]

    async def complete(self, request: LlmRequest) -> LlmCompletion: ...


def check_params(provider: LlmProvider, params: GenerationParams) -> None:
    unsupported = params.set_names() - provider.supported_params
    if unsupported:
        raise UnsupportedParameterError(
            f"{provider.name} does not support {sorted(unsupported)}; remove them from the request"
        )
