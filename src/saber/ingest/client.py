"""A polite HTTP client for the MLB Stats API: throttled, with retries and backoff."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Self

import httpx

BASE_URL = "https://statsapi.mlb.com/api/v1/"
USER_AGENT = "saber-hobby-project/0.1"  # generic on purpose: no personal details
MIN_INTERVAL_S = 1.0
MAX_ATTEMPTS = 5
MAX_WAIT_S = 60.0


class FetchError(RuntimeError):
    """A request failed for good: a non-retryable status, or every attempt failed."""


class StatsApiClient:
    """Sends GET requests at least `min_interval` seconds apart.

    `transport`, `sleep` and `clock` exist so tests can run without a network or real waiting.
    """

    def __init__(
        self,
        *,
        min_interval: float = MIN_INTERVAL_S,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._http = httpx.Client(
            base_url=BASE_URL,
            headers={"User-Agent": USER_AGENT},
            timeout=30.0,
            transport=transport,
        )
        self._min_interval = min_interval
        self._sleep = sleep
        self._clock = clock
        self._last_request: float | None = None
        self.request_count = 0

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_exc: object) -> None:
        self._http.close()

    def get(self, path: str, params: dict[str, str | int] | None = None) -> bytes:
        """Return the body of a successful JSON response, or raise FetchError.

        Retries network errors, 429 (too many requests), 5xx and bodies that are not JSON.
        """
        problem = ""
        for attempt in range(MAX_ATTEMPTS):
            retry_after = 0.0
            self._throttle()
            try:
                response = self._http.get(path, params=params)
            except httpx.TransportError as exc:
                problem = f"{type(exc).__name__}: {exc}"
            else:
                if response.status_code == 200:
                    if _is_json(response):
                        return response.content
                    problem = "response was not valid JSON"
                elif response.status_code == 429 or response.status_code >= 500:
                    problem = f"HTTP {response.status_code}"
                    retry_after = _retry_after(response)
                else:
                    raise FetchError(f"GET {path} failed: HTTP {response.status_code}")
            if attempt < MAX_ATTEMPTS - 1:
                self._sleep(min(max(2.0**attempt, retry_after), MAX_WAIT_S))
        raise FetchError(f"GET {path} failed after {MAX_ATTEMPTS} attempts: {problem}")

    def _throttle(self) -> None:
        if self._last_request is not None:
            wait = self._min_interval - (self._clock() - self._last_request)
            if wait > 0:
                self._sleep(wait)
        self._last_request = self._clock()
        self.request_count += 1


def _is_json(response: httpx.Response) -> bool:
    try:
        response.json()
    except ValueError:
        return False
    return True


def _retry_after(response: httpx.Response) -> float:
    """Seconds from a Retry-After header; 0 when missing or given as a date."""
    value = response.headers.get("Retry-After", "")
    return float(value) if value.isdecimal() else 0.0
