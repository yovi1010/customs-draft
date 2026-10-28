"""Structured LLM calls with record/replay and validation (ARCHITECTURE.md §10, §10.2).

Each call is keyed by (provider, model, prompt hash, schema hash, input hash, params).
The answer must validate against the response model. An invalid answer is never stored:
the same request is sent once more (no repair prompt, nothing of the bad answer is
shown), and a second invalid answer fails the call with StructuredOutputError. Adapters
without grammar-constrained output (llm/anthropic.py) rely on this.
"""

import time
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, JsonValue, ValidationError

from docuai.core.ids import stable_sha256
from docuai.core.recording import Recorder, RecordingMode, call_key, recorded_call
from docuai.llm.interface import (
    GenerationParams,
    ImagePart,
    LlmCompletion,
    LlmProvider,
    LlmRequest,
    Part,
    StructuredOutputError,
    TextPart,
    Usage,
    check_params,
)
from docuai.llm.schema import schema_hash, strict_schema

ANSWER_ATTEMPTS = 2  # an answer that doesn't validate is asked for once more


class CallTrace(BaseModel):
    """What the trace store keeps about one call (§10.2)."""

    model_config = ConfigDict(frozen=True)

    call_id: str
    provider: str
    model: str
    prompt_hash: str
    schema_hash: str
    input_hash: str
    usage: Usage
    latency_ms: int
    replayed: bool
    at: datetime
    output: str = ""  # the raw answer (JSON text), for the trace view (§10.2)


def prompt_hash(system: str, user: tuple[Part, ...]) -> str:
    texts: list[JsonValue] = [system, *(p.text for p in user if isinstance(p, TextPart))]
    return stable_sha256(texts)


def input_hash(user: tuple[Part, ...]) -> str:
    images: list[JsonValue] = [part.sha256 for part in user if isinstance(part, ImagePart)]
    return stable_sha256(images)


class LlmClient:
    def __init__(self, provider: LlmProvider, recorder: Recorder, mode: RecordingMode) -> None:
        self._provider = provider
        self._recorder = recorder
        self._mode = mode

    async def structured[T: BaseModel](
        self,
        *,
        model: str,
        system: str,
        user: tuple[Part, ...],
        response_model: type[T],
        params: GenerationParams,
    ) -> tuple[T, CallTrace]:
        check_params(self._provider, params)
        schema = strict_schema(response_model)
        request = LlmRequest(
            model=model,
            system=system,
            user=user,
            schema_name=response_model.__name__,
            json_schema=schema,
            params=params,
        )
        identity: dict[str, JsonValue] = {
            "provider": self._provider.name,
            "model": model,
            "prompt_hash": prompt_hash(system, user),
            "schema_hash": schema_hash(schema),
            "input_hash": input_hash(user),
            # Unset effort stays out of the key, so recordings made before it still match.
            "params": params.model_dump(
                mode="json", exclude={"effort"} if params.effort is None else None
            ),
        }
        started = time.perf_counter()
        calls_made: list[bool] = []

        async def call() -> JsonValue:
            calls_made.append(True)
            spent = Usage()
            for attempt in range(1, ANSWER_ATTEMPTS + 1):
                completion = await self._provider.complete(request)
                spent = Usage(
                    input_tokens=spent.input_tokens + completion.usage.input_tokens,
                    output_tokens=spent.output_tokens + completion.usage.output_tokens,
                )
                try:
                    _parse(completion, response_model, model)  # an invalid answer isn't stored
                except StructuredOutputError:
                    if attempt == ANSWER_ATTEMPTS:
                        raise
                    continue
                dumped: JsonValue = completion.model_copy(update={"usage": spent}).model_dump(
                    mode="json"
                )
                return dumped
            raise AssertionError("unreachable")

        raw = await recorded_call(
            self._recorder, self._mode, kind="llm", request=identity, call=call
        )
        completion = LlmCompletion.model_validate(raw)
        value = _parse(completion, response_model, model)
        trace = CallTrace(
            call_id=f"call-{call_key({'kind': 'llm', 'request': identity})[:24]}",
            provider=self._provider.name,
            model=model,
            prompt_hash=str(identity["prompt_hash"]),
            schema_hash=str(identity["schema_hash"]),
            input_hash=str(identity["input_hash"]),
            usage=completion.usage,
            latency_ms=int((time.perf_counter() - started) * 1000),
            replayed=not calls_made,
            at=datetime.now(UTC),
            output=completion.text,
        )
        return value, trace


def _parse[T: BaseModel](completion: LlmCompletion, response_model: type[T], model: str) -> T:
    try:
        return response_model.model_validate_json(completion.text)
    except ValidationError as exc:
        name = response_model.__name__
        raise StructuredOutputError(
            f"{model} answer does not match {name}: {exc.error_count()} errors"
        ) from exc
