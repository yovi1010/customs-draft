"""OpenAI adapter: Responses API with strict JSON-schema structured output.

POST {base}/responses with ``text.format = json_schema (strict)``. Images are sent as
data URLs. Only ``max_output_tokens`` is supported: the GPT-5 family rejects
``temperature``, and determinism comes from record/replay anyway (ARCHITECTURE.md §10).
An answer that stopped early or was refused is an error, never a partial result.
"""

import httpx
from pydantic import JsonValue, SecretStr

from docuai.core.retry import ProviderError, RetryPolicy, with_retries
from docuai.llm.interface import ImagePart, LlmCompletion, LlmRequest, TextPart, Usage

type Json = dict[str, JsonValue]


class OpenAiResponses:
    name = "openai"
    supported_params = frozenset({"max_output_tokens"})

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
        self._retry = retry or RetryPolicy(call_timeout_s=300)
        self._transport = transport

    async def complete(self, request: LlmRequest) -> LlmCompletion:
        if self._api_key is None:
            raise ProviderError("OPENAI_API_KEY is not set (see docs/open-inputs.md)")
        headers = {"Authorization": f"Bearer {self._api_key.get_secret_value()}"}
        body = self._body(request)
        async with httpx.AsyncClient(transport=self._transport) as client:
            response = await with_retries(
                self._retry,
                lambda: client.post(
                    f"{self._base_url}/responses",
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
                content.append({"type": "input_text", "text": part.text})
            elif isinstance(part, ImagePart):
                content.append(
                    {
                        "type": "input_image",
                        "image_url": f"data:{part.media_type};base64,{part.data_base64}",
                    }
                )
        return {
            "model": request.model,
            "instructions": request.system,
            "input": [{"role": "user", "content": content}],
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": request.schema_name,
                    "schema": request.json_schema,
                    "strict": True,
                }
            },
            "max_output_tokens": request.params.max_output_tokens,
            "store": False,
        }


def _completion(payload: JsonValue) -> LlmCompletion:
    if not isinstance(payload, dict):
        raise ProviderError("response is not an object")
    status = payload.get("status")
    if status != "completed":
        details = payload.get("incomplete_details")
        raise ProviderError(f"response {status}: {details}")
    texts: list[str] = []
    output = payload.get("output")
    for item in output if isinstance(output, list) else []:
        if not isinstance(item, dict) or item.get("type") != "message":
            continue
        parts = item.get("content")
        for part in parts if isinstance(parts, list) else []:
            if not isinstance(part, dict):
                continue
            if part.get("type") == "refusal":
                raise ProviderError(f"model refused: {part.get('refusal')}")
            text = part.get("text")
            if part.get("type") == "output_text" and isinstance(text, str):
                texts.append(text)
    if not texts:
        raise ProviderError("response has no output text")
    usage = payload.get("usage")
    tokens_in = usage.get("input_tokens") if isinstance(usage, dict) else None
    tokens_out = usage.get("output_tokens") if isinstance(usage, dict) else None
    return LlmCompletion(
        text="".join(texts),
        usage=Usage(
            input_tokens=tokens_in if isinstance(tokens_in, int) else 0,
            output_tokens=tokens_out if isinstance(tokens_out, int) else 0,
        ),
        finish_reason="completed",
    )
