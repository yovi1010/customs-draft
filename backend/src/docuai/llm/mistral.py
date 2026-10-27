"""Mistral chat completions adapter with JSON-schema structured output.

POST {base}/chat/completions, response_format json_schema (strict). Images are sent as
data URLs. Supported generation parameters are declared; anything else is refused by
the client before a call is made.
"""

import httpx
from pydantic import JsonValue, SecretStr

from docuai.core.retry import ProviderError, RetryPolicy, with_retries
from docuai.llm.interface import ImagePart, LlmCompletion, LlmRequest, TextPart, Usage

type Json = dict[str, JsonValue]

_STOPPED_EARLY = frozenset({"length", "model_length", "error"})


class MistralChat:
    name = "mistral"
    supported_params = frozenset({"max_output_tokens", "temperature", "seed"})

    def __init__(
        self,
        *,
        api_key: SecretStr | None,
        base_url: str,
        retry: RetryPolicy | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._retry = retry or RetryPolicy()
        self._transport = transport

    async def complete(self, request: LlmRequest) -> LlmCompletion:
        if self._api_key is None:
            raise ProviderError("MISTRAL_API_KEY is not set (see docs/open-inputs.md)")
        body = self._body(request)
        headers = {"Authorization": f"Bearer {self._api_key.get_secret_value()}"}
        async with httpx.AsyncClient(transport=self._transport) as client:
            response = await with_retries(
                self._retry,
                lambda: client.post(
                    f"{self._base_url}/chat/completions",
                    json=body,
                    headers=headers,
                    timeout=self._retry.call_timeout_s,
                ),
            )
        return _completion(response.json())

    def _body(self, request: LlmRequest) -> Json:
        content: list[JsonValue] = []
        for part in request.user:
            if isinstance(part, TextPart):
                content.append({"type": "text", "text": part.text})
            elif isinstance(part, ImagePart):
                content.append(
                    {
                        "type": "image_url",
                        "image_url": f"data:{part.media_type};base64,{part.data_base64}",
                    }
                )
        body: Json = {
            "model": request.model,
            "messages": [
                {"role": "system", "content": request.system},
                {"role": "user", "content": content},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": request.schema_name,
                    "schema": request.json_schema,
                    "strict": True,
                },
            },
            "max_tokens": request.params.max_output_tokens,
        }
        if request.params.temperature is not None:
            body["temperature"] = float(request.params.temperature)
        if request.params.seed is not None:
            body["random_seed"] = request.params.seed
        return body


def _completion(payload: JsonValue) -> LlmCompletion:
    if not isinstance(payload, dict):
        raise ProviderError("chat completion is not an object")
    choices = payload.get("choices")
    first = choices[0] if isinstance(choices, list) and choices else None
    message = first.get("message") if isinstance(first, dict) else None
    text = message.get("content") if isinstance(message, dict) else None
    if not isinstance(text, str):
        raise ProviderError("chat completion has no text content")
    usage = payload.get("usage")
    tokens_in = usage.get("prompt_tokens") if isinstance(usage, dict) else None
    tokens_out = usage.get("completion_tokens") if isinstance(usage, dict) else None
    finish = first.get("finish_reason") if isinstance(first, dict) else None
    if finish in _STOPPED_EARLY:  # e.g. a long invoice over the output budget: half a JSON
        raise ProviderError(f"response stopped early: {finish}")
    return LlmCompletion(
        text=text,
        usage=Usage(
            input_tokens=tokens_in if isinstance(tokens_in, int) else 0,
            output_tokens=tokens_out if isinstance(tokens_out, int) else 0,
        ),
        finish_reason=finish if isinstance(finish, str) else None,
    )
