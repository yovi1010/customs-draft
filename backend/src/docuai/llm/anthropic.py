"""Anthropic adapter: Messages API (official SDK); the answer is JSON text, schema in the prompt.

Anthropic's strict structured output (``output_config.format`` or ``strict: true``)
compiles the schema into a grammar, and the invoice schema is over that grammar's size
limit ("The compiled grammar is too large"; the documented limits are 24 optional and 16
union-typed parameters per request, plus internal ones). So no request asks for a
grammar: the system prompt carries the JSON schema and asks for one JSON object as the
whole reply. The client validates every answer against the Pydantic model before it is
cached and asks once more if it doesn't validate (llm/client.py). One path for every
schema, small or large.

Not a non-strict tool call: measured 2026-10-28, Sonnet 5.5 then leaks tool-call markup
into nullable object parameters, and Haiku 5.5 and Opus 5.5 wrap the answer in an extra
``input`` object (docs/decisions/bakeoff-m1.md).

The reply is the text from its first ``{`` to its last ``}``, so a code fence around the
object doesn't matter; anything else fails validation. Streamed, because the extractors
allow up to 32k output tokens. Only ``max_output_tokens`` and ``effort`` are supported:
current Claude models reject non-default sampling parameters. Adaptive thinking stays on,
at the model's default effort unless the request sets one; thinking blocks are skipped.
An answer that stopped early or was refused is an error, never a partial result.
"""

import json

import anthropic
from anthropic.types import Message
from pydantic import SecretStr

from docuai.core.retry import ProviderError, RetryPolicy
from docuai.llm.interface import ImagePart, LlmCompletion, LlmRequest, TextPart, Usage

type ContentBlock = anthropic.types.TextBlockParam | anthropic.types.ImageBlockParam

ANSWER_AS_JSON = (
    "\n\nReply with one JSON object and nothing else: no prose, no comments. It must"
    " validate against the JSON schema below. Give every property the schema lists; use"
    " null where the schema allows it for a value that isn't there.\n\nJSON schema:\n"
)


class AnthropicMessages:
    name = "anthropic"
    supported_params = frozenset({"max_output_tokens", "effort"})

    def __init__(
        self,
        *,
        api_key: SecretStr | None,
        base_url: str,
        retry: RetryPolicy | None = None,
        http_client: anthropic.DefaultAsyncHttpxClient | None = None,
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._retry = retry or RetryPolicy(call_timeout_s=600)
        self._http_client = http_client

    async def complete(self, request: LlmRequest) -> LlmCompletion:
        if self._api_key is None:
            raise ProviderError("ANTHROPIC_API_KEY is not set (see docs/open-inputs.md)")
        client = anthropic.AsyncAnthropic(
            api_key=self._api_key.get_secret_value(),
            base_url=self._base_url,
            timeout=self._retry.call_timeout_s,
            max_retries=self._retry.attempts - 1,
            http_client=self._http_client,
        )
        output_config: anthropic.types.OutputConfigParam = {}
        if request.params.effort is not None:
            output_config["effort"] = request.params.effort
        schema = json.dumps(request.json_schema, ensure_ascii=False)
        try:
            async with client.messages.stream(
                model=request.model,
                max_tokens=request.params.max_output_tokens,
                system=request.system + ANSWER_AS_JSON + schema,
                messages=[{"role": "user", "content": _content(request)}],
                output_config=output_config or anthropic.omit,
            ) as stream:
                message = await stream.get_final_message()
        except anthropic.APIStatusError as exc:
            raise ProviderError(
                f"provider returned {exc.status_code}: {exc.message[:300]}",
                status=exc.status_code,
            ) from exc
        except anthropic.APIConnectionError as exc:
            raise ProviderError(f"provider unreachable: {exc}") from exc
        return _completion(message)


def _content(request: LlmRequest) -> list[ContentBlock]:
    content: list[ContentBlock] = []
    for part in request.user:
        if isinstance(part, TextPart):
            content.append({"type": "text", "text": part.text})
        elif isinstance(part, ImagePart):
            content.append(
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": part.media_type,
                        "data": part.data_base64,
                    },
                }
            )
    return content


def json_object(text: str) -> str:
    """The text from its first ``{`` to its last ``}`` (drops a code fence or a preamble)."""
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if 0 <= start < end else text


def _completion(message: Message) -> LlmCompletion:
    if message.stop_reason == "refusal":
        raise ProviderError(f"model refused: {message.stop_details}")
    if message.stop_reason not in ("end_turn", "stop_sequence"):
        raise ProviderError(f"response stopped early: {message.stop_reason}")
    text = "".join(block.text for block in message.content if block.type == "text")
    if not text:
        raise ProviderError("response has no output text")
    return LlmCompletion(
        text=json_object(text),
        usage=Usage(
            input_tokens=message.usage.input_tokens,
            output_tokens=message.usage.output_tokens,
        ),
        finish_reason=message.stop_reason,
    )
