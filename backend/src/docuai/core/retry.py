"""Retries with backoff for provider calls, and timeouts derived from them (ARCHITECTURE.md §8).

A stage's timeout is ``call_timeout x attempts + backoff + margin``, computed here, so a
parent timeout can never be shorter than the child call it waits for.
"""

import asyncio
import random
from collections.abc import Awaitable, Callable

import httpx
from pydantic import BaseModel, ConfigDict

RETRY_STATUSES = frozenset({408, 409, 425, 429, 500, 502, 503, 504})


class RetryPolicy(BaseModel):
    model_config = ConfigDict(frozen=True)

    call_timeout_s: float = 120.0
    attempts: int = 3
    base_delay_s: float = 1.0
    max_delay_s: float = 20.0
    margin_s: float = 5.0

    def delay(self, attempt: int, retry_after: float | None = None) -> float:
        """Exponential backoff with jitter; a server's Retry-After wins when it is longer."""
        backoff = min(self.max_delay_s, self.base_delay_s * 2.0 ** (attempt - 1))
        jittered = backoff * (0.5 + random.random() / 2)
        return max(jittered, retry_after or 0.0)

    @property
    def total_timeout_s(self) -> float:
        """Upper bound for the whole retried call: what a parent stage must allow."""
        backoff = sum(
            min(self.max_delay_s, self.base_delay_s * 2.0**n) for n in range(self.attempts)
        )
        return self.call_timeout_s * self.attempts + backoff + self.margin_s


class ProviderError(RuntimeError):
    """A provider call failed for good (non-retryable status, or retries exhausted)."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


def _retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("retry-after")
    try:
        return float(value) if value is not None else None
    except ValueError:
        return None


async def with_retries(
    policy: RetryPolicy, send: Callable[[], Awaitable[httpx.Response]]
) -> httpx.Response:
    """Call ``send`` until it returns a non-retryable response; raise ProviderError otherwise."""
    for attempt in range(1, policy.attempts + 1):
        try:
            response = await asyncio.wait_for(send(), timeout=policy.call_timeout_s)
        except (TimeoutError, httpx.TransportError) as exc:
            if attempt == policy.attempts:
                raise ProviderError(
                    f"provider unreachable after {attempt} attempts: {exc}"
                ) from exc
            await asyncio.sleep(policy.delay(attempt))
            continue
        if response.status_code < 400:
            return response
        if response.status_code not in RETRY_STATUSES or attempt == policy.attempts:
            raise ProviderError(
                f"provider returned {response.status_code}: {response.text[:300]}",
                status=response.status_code,
            )
        await asyncio.sleep(policy.delay(attempt, _retry_after(response)))
    raise ProviderError("unreachable")  # the loop always returns or raises
