"""The MLB Stats API client: the shared polite client, limited to JSON responses."""

from __future__ import annotations

import json
import time
from collections.abc import Callable

import httpx

from saber.download import MIN_INTERVAL_S, PoliteClient

BASE_URL = "https://statsapi.mlb.com/api/v1/"


class StatsApiClient(PoliteClient):
    """A PoliteClient that takes paths relative to the MLB Stats API."""

    def __init__(
        self,
        *,
        min_interval: float = MIN_INTERVAL_S,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        super().__init__(
            base_url=BASE_URL,
            min_interval=min_interval,
            transport=transport,
            sleep=sleep,
            clock=clock,
        )

    def get(self, path: str, params: dict[str, str | int] | None = None) -> bytes:
        """Return the body of a successful JSON response, or raise FetchError."""
        return self.get_checked(path, _check_json, params)


def _check_json(body: bytes) -> str | None:
    try:
        json.loads(body)
    except ValueError:
        return "response was not valid JSON"
    return None
