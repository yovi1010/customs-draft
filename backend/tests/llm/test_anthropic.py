import json

import anthropic
import httpx2
import pytest
from pydantic import BaseModel, Field, JsonValue, SecretStr

from docuai.core.retry import ProviderError, RetryPolicy
from docuai.llm.anthropic import AnthropicMessages, json_object
from docuai.llm.interface import GenerationParams, ImagePart, LlmRequest, TextPart
from docuai.llm.schema import strict_schema

FAST = RetryPolicy(call_timeout_s=5, attempts=1)
ANSWER = '{"amount": "1", "lines": 2}'

type Block = dict[str, JsonValue]


class Total(BaseModel):
    amount: str
    lines: int = Field(ge=1)


REQUEST = LlmRequest(
    model="claude-haiku-5-5",
    system="Extract.",
    user=(
        TextPart(text="[L1] Total"),
        ImagePart(media_type="image/png", data_base64="aGk=", sha256="a" * 64),
    ),
    schema_name="Total",
    json_schema=strict_schema(Total),
    params=GenerationParams(max_output_tokens=500),
)


def text(value: str) -> Block:
    return {"type": "text", "text": value}


def sse(message: Block, blocks: list[Block]) -> bytes:
    """A streamed Messages response: start, one delta per text block, stop."""
    events: list[tuple[str, Block]] = [
        ("message_start", {"type": "message_start", "message": {**message, "content": []}})
    ]
    for index, block in enumerate(blocks):
        start: Block = text("") if block["type"] == "text" else dict(block)
        events.append(
            ("content_block_start", {"type": "content_block_start", "index": index,
                                     "content_block": start})
        )  # fmt: skip
        if block["type"] == "text":
            delta: Block = {"type": "text_delta", "text": block["text"]}
            events.append(
                ("content_block_delta", {"type": "content_block_delta", "index": index,
                                         "delta": delta})
            )  # fmt: skip
        events.append(("content_block_stop", {"type": "content_block_stop", "index": index}))
    events.append(
        ("message_delta", {"type": "message_delta",
                           "delta": {"stop_reason": message["stop_reason"]},
                           "usage": message["usage"]})
    )  # fmt: skip
    events.append(("message_stop", {"type": "message_stop"}))
    return "".join(f"event: {e}\ndata: {json.dumps(d)}\n\n" for e, d in events).encode()


def adapter(
    stop_reason: str, blocks: list[Block], seen: list[JsonValue] | None = None
) -> AnthropicMessages:
    message: Block = {
        "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-haiku-5-5",
        "stop_reason": stop_reason, "stop_sequence": None,
        "usage": {"input_tokens": 120, "output_tokens": 9},
    }  # fmt: skip

    def handler(request: httpx2.Request) -> httpx2.Response:
        if seen is not None:
            seen.append(json.loads(request.content))
        return httpx2.Response(
            200, content=sse(message, blocks), headers={"content-type": "text/event-stream"}
        )

    return AnthropicMessages(
        api_key=SecretStr("k"), base_url="https://api.test", retry=FAST,
        http_client=anthropic.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(handler)),
    )  # fmt: skip


async def test_the_schema_goes_in_the_prompt_not_into_a_grammar() -> None:
    seen: list[JsonValue] = []
    blocks: list[Block] = [{"type": "thinking", "thinking": "", "signature": "s"}, text(ANSWER)]
    completion = await adapter("end_turn", blocks, seen).complete(REQUEST)
    assert completion.text == ANSWER
    assert (completion.usage.input_tokens, completion.usage.output_tokens) == (120, 9)
    body = seen[0]
    assert isinstance(body, dict)
    assert body["model"] == "claude-haiku-5-5"
    system = str(body["system"])
    assert system.startswith("Extract.")
    assert json.dumps(strict_schema(Total)) in system  # the whole schema, minimum included
    assert body["max_tokens"] == 500
    assert "temperature" not in body
    assert "output_config" not in body  # no grammar, so a large schema is not refused
    assert "tools" not in body
    content = body["messages"][0]["content"]  # type: ignore[call-overload,index]
    assert content[0] == {"type": "text", "text": "[L1] Total"}
    assert content[1]["source"]["data"] == "aGk="


@pytest.mark.parametrize(
    ("reply", "answer"),
    [
        (ANSWER, ANSWER),
        (f"```json\n{ANSWER}\n```", ANSWER),
        (f"Here it is:\n{ANSWER}", ANSWER),
        ("no object at all", "no object at all"),  # left for validation to reject
    ],
)
def test_the_answer_is_the_outermost_json_object(reply: str, answer: str) -> None:
    assert json_object(reply) == answer


async def test_a_fenced_reply_is_unwrapped() -> None:
    completion = await adapter("end_turn", [text(f"```json\n{ANSWER}\n```")]).complete(REQUEST)
    assert completion.text == ANSWER


@pytest.mark.parametrize("stop_reason", ["max_tokens", "refusal"])
async def test_incomplete_answer_is_an_error(stop_reason: str) -> None:
    with pytest.raises(ProviderError):
        await adapter(stop_reason, [text('{"amount": ')]).complete(REQUEST)


async def test_missing_key_is_an_error() -> None:
    provider = AnthropicMessages(api_key=None, base_url="https://api.test")
    with pytest.raises(ProviderError, match="ANTHROPIC_API_KEY"):
        await provider.complete(REQUEST)


async def test_effort_is_sent_only_when_set() -> None:
    seen: list[JsonValue] = []
    await adapter("end_turn", [text(ANSWER)], seen).complete(REQUEST)
    medium = REQUEST.model_copy(
        update={"params": GenerationParams(max_output_tokens=500, effort="medium")}
    )
    await adapter("end_turn", [text(ANSWER)], seen).complete(medium)
    assert isinstance(seen[0], dict)
    assert "output_config" not in seen[0]
    assert seen[1]["output_config"] == {"effort": "medium"}  # type: ignore[call-overload,index]
