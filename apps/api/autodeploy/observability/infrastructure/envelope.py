"""The wire format of Sentry SDKs: https://develop.sentry.dev/sdk/foundations/envelopes/"""

import json
import time
import zlib
from collections.abc import AsyncIterable
from compression import zstd
from typing import Any

import brotli  # type: ignore[import-untyped]

from autodeploy.observability.core.application.exceptions import (
    EnvelopeTooLarge,
    InvalidEnvelope,
    TooManyErrors,
)
from autodeploy.projects.core.domain.ids import ApplicationID

MAX_BODY = 2 * 1024**2
MAX_UNPACKED = 5 * 1024**2
PER_MINUTE = 300  # events of one application


async def read_body(chunks: AsyncIterable[bytes], encoding: str) -> bytes:
    body = bytearray()
    async for chunk in chunks:
        body += chunk
        if len(body) > MAX_BODY:
            raise EnvelopeTooLarge("Too large")
    unpacked = _unpack(bytes(body), encoding.strip().lower())
    if len(unpacked) > MAX_UNPACKED:
        raise EnvelopeTooLarge("Too large")
    return unpacked


def _unpack(body: bytes, encoding: str) -> bytes:
    """Stops right after the limit: a small body can unpack to gigabytes."""
    limit = MAX_UNPACKED + 1
    try:
        match encoding:
            case "" | "identity":
                return body
            case "gzip":
                return zlib.decompressobj(31).decompress(body, limit)
            case "deflate":
                return zlib.decompressobj().decompress(body, limit)
            case "br":
                result: bytes = brotli.Decompressor().process(body, output_buffer_limit=limit)
                return result
            case "zstd":
                return zstd.ZstdDecompressor().decompress(body, limit)
    except (zlib.error, brotli.error, zstd.ZstdError) as error:
        raise InvalidEnvelope("Damaged content") from error
    raise InvalidEnvelope("Unknown Content-Encoding")


def read_events(body: bytes) -> list[dict[str, Any]]:
    """Errors and messages. Transactions, sessions, replays and the like are skipped."""
    events = []
    _, position = _line(body, 0)  # the envelope's own headers
    while position < len(body):
        line, position = _line(body, position)
        if not line.strip():
            continue
        headers = _object(line)
        length = headers.get("length")
        if isinstance(length, int) and length >= 0:
            payload, position = body[position : position + length], position + length
            position += body[position : position + 1] == b"\n"
        else:
            payload, position = _line(body, position)
        if headers.get("type") == "event":
            events.append(_object(payload))
    return events


def _line(body: bytes, start: int) -> tuple[bytes, int]:
    end = body.find(b"\n", start)
    return (body[start:], len(body)) if end < 0 else (body[start:end], end + 1)


def _object(raw: bytes) -> dict[str, Any]:
    try:
        value = json.loads(raw)
    except (ValueError, RecursionError) as error:
        raise InvalidEnvelope("Not a Sentry envelope") from error
    if not isinstance(value, dict):
        raise InvalidEnvelope("Not a Sentry envelope")
    return value


class RateLimit:
    """An error in a loop must not fill the database.
    shortcut: counts in this process, move it to Postgres when the API runs more than once."""

    def __init__(self) -> None:
        self._minute = 0
        self._counts: dict[ApplicationID, int] = {}

    def take(self, id: ApplicationID, events: int) -> None:
        minute = int(time.time() // 60)
        if minute != self._minute:
            self._minute, self._counts = minute, {}
        self._counts[id] = self._counts.get(id, 0) + events
        if self._counts[id] > PER_MINUTE:
            raise TooManyErrors("Too many errors, try again in a minute")
