import json
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from pydantic import BaseModel, SecretStr

from docuai.core.recording import FileRecorder, RecordingMissingError, RecordingMode
from docuai.core.retry import ProviderError, RetryPolicy
from docuai.llm.client import LlmClient
from docuai.llm.interface import (
    GenerationParams,
    ImagePart,
    LlmCompletion,
    LlmRequest,
    StructuredOutputError,
    TextPart,
    UnsupportedParameterError,
    Usage,
)
from docuai.llm.mistral import MistralChat
from docuai.llm.schema import strict_schema

FAST = RetryPolicy(call_timeout_s=5, attempts=2, base_delay_s=0.001, max_delay_s=0.002)
TRUNCATED = '{"amount": "1", "lin'  # half a JSON document
PARAMS = GenerationParams(max_output_tokens=500, temperature=Decimal(0))


class Total(BaseModel):
    amount: str
    currency: str | None = None
    lines: list[str] = []


class ScriptedProvider:
    """Answers with fixed texts and records the requests it saw."""

    name = "scripted"

    def __init__(self, *answers: str, supported: frozenset[str] | None = None) -> None:
        self.answers = list(answers)
        self.requests: list[LlmRequest] = []
        self.supported_params = supported or frozenset({"max_output_tokens", "temperature"})

    async def complete(self, request: LlmRequest) -> LlmCompletion:
        self.requests.append(request)
        return LlmCompletion(
            text=self.answers.pop(0), usage=Usage(input_tokens=10, output_tokens=5)
        )


def client(
    tmp_path: Path, provider: ScriptedProvider, mode: RecordingMode = RecordingMode.LIVE
) -> LlmClient:
    return LlmClient(provider, FileRecorder(tmp_path), mode)


def test_strict_schema_requires_everything_and_forbids_extras() -> None:
    schema = strict_schema(Total)
    assert schema["required"] == ["amount", "currency", "lines"]
    assert schema["additionalProperties"] is False
    assert "default" not in json.dumps(schema)


async def test_structured_call_validates_records_and_replays(tmp_path: Path) -> None:
    provider = ScriptedProvider('{"amount": "48320.00", "currency": "EUR", "lines": []}')
    user = (TextPart(text="[L1] Total 48.320,00 EUR"),)
    value, trace = await client(tmp_path, provider).structured(
        model="m", system="Extract.", user=user, response_model=Total, params=PARAMS
    )
    assert value == Total(amount="48320.00", currency="EUR")
    assert not trace.replayed
    assert provider.requests[0].json_schema == strict_schema(Total)

    offline = ScriptedProvider()  # no answers: any live call would fail
    again, replay_trace = await client(tmp_path, offline, RecordingMode.REPLAY).structured(
        model="m", system="Extract.", user=user, response_model=Total, params=PARAMS
    )
    assert again == value
    assert replay_trace.replayed
    assert replay_trace.call_id == trace.call_id


async def test_a_changed_prompt_is_a_different_recording(tmp_path: Path) -> None:
    await client(
        tmp_path, ScriptedProvider('{"amount": "1", "currency": null, "lines": []}')
    ).structured(
        model="m", system="v1", user=(TextPart(text="x"),), response_model=Total, params=PARAMS
    )
    with pytest.raises(RecordingMissingError):
        await client(tmp_path, ScriptedProvider(), RecordingMode.REPLAY).structured(
            model="m", system="v2", user=(TextPart(text="x"),), response_model=Total, params=PARAMS
        )


async def test_effort_is_a_different_recording(tmp_path: Path) -> None:
    answer = '{"amount": "1", "currency": null, "lines": []}'
    supported = frozenset({"max_output_tokens", "temperature", "effort"})
    await client(tmp_path, ScriptedProvider(answer, supported=supported)).structured(
        model="m", system="s", user=(), response_model=Total, params=PARAMS
    )
    medium = PARAMS.model_copy(update={"effort": "medium"})
    with pytest.raises(RecordingMissingError):
        await client(
            tmp_path, ScriptedProvider(supported=supported), RecordingMode.REPLAY
        ).structured(model="m", system="s", user=(), response_model=Total, params=medium)


async def test_unsupported_parameters_are_refused_not_dropped(tmp_path: Path) -> None:
    provider = ScriptedProvider("{}", supported=frozenset({"max_output_tokens"}))
    with pytest.raises(UnsupportedParameterError, match="temperature"):
        await client(tmp_path, provider).structured(
            model="m", system="s", user=(), response_model=Total, params=PARAMS
        )
    assert provider.requests == []


async def test_two_invalid_answers_are_an_error_not_repaired(tmp_path: Path) -> None:
    provider = ScriptedProvider('{"amount": 12}', '{"amount": 13}')
    with pytest.raises(StructuredOutputError, match="Total"):
        await client(tmp_path, provider).structured(
            model="m", system="s", user=(), response_model=Total, params=PARAMS
        )
    assert len(provider.requests) == 2
    assert provider.requests[0] == provider.requests[1]  # the same request, no repair prompt


async def test_an_invalid_answer_is_asked_once_more(tmp_path: Path) -> None:
    good = '{"amount": "12", "currency": null, "lines": []}'
    provider = ScriptedProvider("not json", good)
    value, trace = await client(tmp_path, provider).structured(
        model="m", system="s", user=(), response_model=Total, params=PARAMS
    )
    assert value.amount == "12"
    assert (trace.usage.input_tokens, trace.usage.output_tokens) == (20, 10)  # both counted
    assert trace.output == good


async def test_an_invalid_answer_is_not_recorded(tmp_path: Path) -> None:
    """A bad answer must not be replayed forever from the cache: the next run asks again."""
    with pytest.raises(StructuredOutputError):
        await client(tmp_path, ScriptedProvider('{"amount": 12}', "{}")).structured(
            model="m", system="s", user=(), response_model=Total, params=PARAMS
        )
    with pytest.raises(RecordingMissingError):
        await client(tmp_path, ScriptedProvider(), RecordingMode.REPLAY).structured(
            model="m", system="s", user=(), response_model=Total, params=PARAMS
        )
    value, _ = await client(
        tmp_path, ScriptedProvider('{"amount": "12", "currency": null, "lines": []}')
    ).structured(model="m", system="s", user=(), response_model=Total, params=PARAMS)
    assert value.amount == "12"


@pytest.mark.parametrize("finish", ["length", "model_length", "error"])
async def test_mistral_refuses_an_answer_that_stopped_early(finish: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": TRUNCATED}, "finish_reason": finish}],
                "usage": {"prompt_tokens": 120, "completion_tokens": 4000},
            },
        )

    chat = MistralChat(
        api_key=SecretStr("k"), base_url="https://api.test/v1", retry=FAST,
        transport=httpx.MockTransport(handler),
    )  # fmt: skip
    request = LlmRequest(
        model="mistral-large-latest", system="Extract.", user=(TextPart(text="[L1] Total"),),
        schema_name="Total", json_schema=strict_schema(Total), params=PARAMS,
    )  # fmt: skip
    with pytest.raises(ProviderError, match="stopped early"):
        await chat.complete(request)


async def test_mistral_request_and_response_shape() -> None:
    seen: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": '{"amount": "1"}'}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 120, "completion_tokens": 9},
            },
        )

    chat = MistralChat(
        api_key=SecretStr("k"), base_url="https://api.test/v1", retry=FAST,
        transport=httpx.MockTransport(handler),
    )  # fmt: skip
    request = LlmRequest(
        model="mistral-large-latest",
        system="Extract.",
        user=(
            TextPart(text="[L1] Total"),
            ImagePart(media_type="image/png", data_base64="aGk=", sha256="a" * 64),
        ),
        schema_name="Total",
        json_schema=strict_schema(Total),
        params=PARAMS,
    )
    completion = await chat.complete(request)
    body = seen[0]
    assert body["response_format"]["json_schema"]["strict"] is True  # type: ignore[index]
    assert body["temperature"] == 0.0
    assert body["messages"][1]["content"][1]["image_url"] == "data:image/png;base64,aGk="  # type: ignore[index]
    assert completion.text == '{"amount": "1"}'
    assert (completion.usage.input_tokens, completion.finish_reason) == (120, "stop")
