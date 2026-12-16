"""Polite, cache-first downloads shared by every scripted source.

The file path is the cache key: a file that exists is not requested again unless asked to refresh.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Self

import httpx

USER_AGENT = "saber-hobby-project/0.1"  # generic on purpose: no personal details
MIN_INTERVAL_S = 1.0
MAX_ATTEMPTS = 5
MAX_WAIT_S = 60.0

# Looks at a response body and returns what is wrong with it, or None when it is usable.
Check = Callable[[bytes], str | None]


class FetchError(RuntimeError):
    """A request failed for good: a non-retryable status, or every attempt failed."""


class PoliteClient:
    """Sends GET requests at least `min_interval` seconds apart.

    `transport`, `sleep` and `clock` exist so tests can run without a network or real waiting.
    """

    def __init__(
        self,
        *,
        base_url: str = "",
        min_interval: float = MIN_INTERVAL_S,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._http = httpx.Client(
            base_url=base_url,
            headers={"User-Agent": USER_AGENT},
            timeout=120.0,  # Savant takes a while to prepare several days of pitches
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

    def get_checked(
        self, url: str, check: Check, params: dict[str, str | int] | None = None
    ) -> bytes:
        """Return the body of a successful response that passes `check`, or raise FetchError.

        Retries network errors, 429 (too many requests), 5xx and bodies that fail the check.
        """
        problem: str | None = None
        for attempt in range(MAX_ATTEMPTS):
            retry_after = 0.0
            self._throttle()
            try:
                response = self._http.get(url, params=params)
            except httpx.TransportError as exc:
                problem = f"{type(exc).__name__}: {exc}"
            else:
                if response.status_code == 200:
                    problem = check(response.content)
                    if problem is None:
                        return response.content
                elif response.status_code == 429 or response.status_code >= 500:
                    problem = f"HTTP {response.status_code}"
                    retry_after = _retry_after(response)
                else:
                    raise FetchError(f"GET {url} failed: HTTP {response.status_code}")
            if attempt < MAX_ATTEMPTS - 1:
                self._sleep(min(max(2.0**attempt, retry_after), MAX_WAIT_S))
        raise FetchError(f"GET {url} failed after {MAX_ATTEMPTS} attempts: {problem}")

    def _throttle(self) -> None:
        if self._last_request is not None:
            wait = self._min_interval - (self._clock() - self._last_request)
            if wait > 0:
                self._sleep(wait)
        self._last_request = self._clock()
        self.request_count += 1


@dataclass(frozen=True)
class RemoteFile:
    """One file to download: where it is, where it is cached, and how to check it."""

    url: str
    path: Path
    check: Check


@dataclass
class FetchResult:
    downloaded: int = 0
    cached: int = 0


def fetch_files(
    client: PoliteClient,
    files: Iterable[RemoteFile],
    *,
    refresh: bool = False,
    log: Callable[[str], None] = print,
) -> FetchResult:
    """Download each file that is not cached yet, or every file when `refresh` is set.

    A refresh replaces a cached file only after the new copy has passed its check.
    """
    result = FetchResult()
    for file in files:
        if file.path.exists() and not refresh:
            result.cached += 1
            log(f"cached      {file.path}")
            continue
        body = client.get_checked(file.url, file.check)
        write_cache_file(file.path, body)
        result.downloaded += 1
        log(f"downloaded  {file.path}  ({len(body) / 1_000_000:.1f} MB)")
    return result


def write_cache_file(path: Path, body: bytes) -> None:
    """Write to a temp name, then rename, so a killed run never leaves a broken cache file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".partial")
    partial.write_bytes(body)
    partial.replace(path)


def _retry_after(response: httpx.Response) -> float:
    """Seconds from a Retry-After header; 0 when missing or given as a date."""
    value = response.headers.get("Retry-After", "")
    return float(value) if value.isdecimal() else 0.0
