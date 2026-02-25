"""Retry logic for Google API calls with exponential backoff."""
from __future__ import annotations

import time
from typing import Any, Callable, TypeVar

from googleapiclient.errors import HttpError

T = TypeVar("T")

RETRIABLE_STATUS_CODES = {429, 500, 503}


def with_retry(
    func: Callable[[], T],
    max_retries: int = 3,
    backoff_base: float = 2.0,
) -> T:
    """Execute func with exponential backoff on retriable HTTP errors.

    Retries on 429 (rate limit), 500 (internal error), 503 (service unavailable).
    """
    for attempt in range(max_retries + 1):
        try:
            return func()
        except HttpError as e:
            if e.resp.status in RETRIABLE_STATUS_CODES and attempt < max_retries:
                wait = backoff_base ** attempt
                time.sleep(wait)
                continue
            raise
