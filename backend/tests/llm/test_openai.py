import json

import httpx
import pytest
from pydantic import BaseModel, JsonValue, SecretStr

from docuai.core.retry import ProviderError, RetryPolicy
from docuai.llm.interface import GenerationParams, ImagePart, LlmRequest, TextPart
from docuai.llm.openai import OpenAiResponses
from docuai.llm.schema import strict_schema

FAST = RetryPolicy(call_timeout_s=5, attempts=2, base_delay_s=0.001, max_delay_s=0.002)


class Total(BaseModel):
    amount: str


REQUEST = LlmRequest(
    model="gpt-5.5",
    system="Extract.",
    user=(
        TextPart(text="[L1] Total"),
        ImagePart(media_type="image/png", data_base64="aGk=", sha256="a" * 64),
    ),
    schema_name="Total",
    json_schema=strict_schema(Total),
    params=GenerationParams(max_output_tokens=500),
)


def adapter(answer: dict[str, JsonValue], seen: list[JsonValue] | None = None) -> OpenAiResponses:
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(json.loads(request.content))
        return httpx.Response(200, json=answer)

    return OpenAiResponses(
        api_key=SecretStr("k"), base_url="https://api.test/v1", retry=FAST,
        transport=httpx.MockTransport(handler),
    )  # fmt: skip


def message(*parts: dict[str, JsonValue]) -> dict[str, JsonValue]:
    return {"type": "message", "role": "assistant", "content": list(parts)}


async def test_request_and_response_shape() -> None:
    seen: list[JsonValue] = []
    answer: dict[str, JsonValue] = {
        "status": "completed",
        "output": [
            {"type": "reasoning", "summary": []},
            message({"type": "output_text", "text": '{"amount": "1"}'}),
        ],
        "usage": {"input_tokens": 120, "output_tokens": 9},
    }
    completion = await adapter(answer, seen).complete(REQUEST)
    body = seen[0]
    assert isinstance(body, dict)
    assert body["text"] == {
        "format": {
            "type": "json_schema",
            "name": "Total",
            "schema": strict_schema(Total),
            "strict": True,
        }
    }
    assert body["instructions"] == "Extract."
    assert body["store"] is False
    assert "temperature" not in body
    assert body["input"] == [
        {
            "role": "user",
            "content": [
                {"type": "input_text", "text": "[L1] Total"},
                {"type": "input_image", "image_url": "data:image/png;base64,aGk="},
            ],
        }
    ]
    assert completion.text == '{"amount": "1"}'
    assert (completion.usage.input_tokens, completion.usage.output_tokens) == (120, 9)


async def test_temperature_is_not_supported() -> None:
    assert "temperature" not in adapter({}).supported_params


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        (
            {
                "status": "incomplete",
                "incomplete_details": {"reason": "max_output_tokens"},
                "output": [message({"type": "output_text", "text": '{"amo'})],
            },
            "max_output_tokens",
        ),
        (
            {"status": "completed", "output": [message({"type": "refusal", "refusal": "no"})]},
            "refused",
        ),
        ({"status": "completed", "output": []}, "no output text"),
    ],
)
async def test_cut_off_refused_or_empty_answers_are_errors(
    answer: dict[str, JsonValue], error: str
) -> None:
    with pytest.raises(ProviderError, match=error):
        await adapter(answer).complete(REQUEST)


async def test_missing_key_is_a_clear_error() -> None:
    responses = OpenAiResponses(api_key=None, base_url="https://api.test/v1")
    with pytest.raises(ProviderError, match="OPENAI_API_KEY"):
        await responses.complete(REQUEST)
