"""A single bounded transport retry; content repair belongs to its authoring stage."""
import asyncio

import httpx
from openai import APIConnectionError, APIStatusError


def is_transient(error: BaseException) -> bool:
    if isinstance(error, asyncio.CancelledError):
        return False
    if isinstance(error, (TimeoutError, httpx.TransportError, APIConnectionError)):
        return True
    if isinstance(error, (APIStatusError, httpx.HTTPStatusError)):
        status = error.response.status_code
        return status == 429 or 500 <= status < 600
    return False
