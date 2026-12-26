"""Reads what a Sentry SDK sends. Everything in it is untrusted: any field can be missing or of another type.

https://develop.sentry.dev/sdk/foundations/envelopes/event-payloads/
"""

import hashlib
import json
import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from autodeploy.observability.core.domain.enums import IssueLevel

MAX_BYTES = 64_000  # of one stored event
MAX_FRAMES = 50
MAX_ITEMS = 50

_SECRET = re.compile(
    r"passw|secret|token|authorization|cookie|api.?key|credential|session|csrf|private", re.I
)
# Parts that differ between two occurrences of the same problem.
_CHANGING = re.compile(r"\b[0-9a-f]{8,}\b|0x[0-9a-f]+|\d+", re.I)


@dataclass(slots=True, frozen=True)
class ErrorReport:
    title: str
    culprit: str
    level: IssueLevel
    release: str | None
    fingerprint: str  # equal for events of the same issue
    content: dict[str, Any]


def read_report(event: dict[str, Any]) -> ErrorReport:
    exceptions = [_exception(item) for item in _values(event.get("exception"))][-10:]
    message = _message(event)
    main = exceptions[-1] if exceptions else None  # the last one was raised last
    if main:
        first_line = main["value"].strip().split("\n")[0]
        title = f"{main['type']}: {first_line}" if first_line else main["type"]
    else:
        title = message.strip().split("\n")[0]
    where = _own(main["frames"])[-1:] if main else []
    transaction = _text(event.get("transaction"), 200)
    return ErrorReport(
        title=(title or "(no message)")[:300],
        culprit=(f"{where[0]['file']} in {where[0]['function']}" if where else transaction)[:300],
        level=_level(event.get("level")),
        release=_text(event.get("release"), 200) or None,
        fingerprint=_fingerprint(event, exceptions, message),
        content=_shrink(
            {
                "message": message,
                "platform": _text(event.get("platform"), 50),
                "release": _text(event.get("release"), 200),
                "environment": _text(event.get("environment"), 100),
                "server_name": _text(event.get("server_name"), 200),
                "transaction": transaction,
                "trace_id": _trace_id(event),
                "sdk": " ".join(_text(_dict(event.get("sdk")).get(key), 50) for key in ("name", "version")),
                "tags": _pairs(event.get("tags")),
                "user": _clean(_dict(event.get("user"))),
                "request": _request(_dict(event.get("request"))),
                "exceptions": exceptions,
                "breadcrumbs": [_breadcrumb(item) for item in _values(event.get("breadcrumbs"))[-30:]],
                "extra": _clean(_dict(event.get("extra"))),
            }
        ),
    )


def _text(value: Any, limit: int = 500) -> str:
    if value is None:
        return ""
    text = value if isinstance(value, str) else str(value)
    # Postgres stores neither of these in JSON.
    return text[:limit].replace("\0", "").encode("utf-8", "replace").decode()


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _values(value: Any) -> list[dict[str, Any]]:
    """Both {"values": [...]} and a plain list are allowed."""
    found = value.get("values") if isinstance(value, dict) else value
    return [item for item in found if isinstance(item, dict)] if isinstance(found, list) else []


def _pairs(value: Any) -> dict[str, str]:
    """Tags and headers come as an object or as a list of pairs."""
    if isinstance(value, list):
        value = {str(item[0]): item[1] for item in value if isinstance(item, list) and len(item) == 2}
    return {_text(name, 200): text for name, text in _clean(_dict(value)).items() if isinstance(text, str)}


def _clean(value: Any, depth: int = 0) -> Any:
    """Shorten, and hide what looks like a secret. SDKs do that too, unless configured otherwise."""
    if isinstance(value, dict) and depth < 4:
        return {
            _text(name, 100): "[removed]" if _SECRET.search(str(name)) else _clean(item, depth + 1)
            for name, item in list(value.items())[:MAX_ITEMS]
        }
    if isinstance(value, list) and depth < 4:
        return [_clean(item, depth + 1) for item in value[:MAX_ITEMS]]
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int | float) and math.isfinite(value) and abs(value) < 2**53:
        return value
    return _text(value)


def _level(value: Any) -> IssueLevel:
    try:
        return IssueLevel(value)
    except ValueError:
        return IssueLevel.ERROR


def _message(event: dict[str, Any]) -> str:
    entry = event.get("logentry") or event.get("message")
    if isinstance(entry, dict):
        entry = entry.get("formatted") or entry.get("message")
    return _text(entry, 2000)


def _trace_id(event: dict[str, Any]) -> str | None:
    value = _text(_dict(_dict(event.get("contexts")).get("trace")).get("trace_id"))
    return value if re.fullmatch(r"[0-9a-f]{32}", value) else None


def _exception(item: dict[str, Any]) -> dict[str, Any]:
    frames = _dict(item.get("stacktrace")).get("frames")
    frames = (
        [_frame(frame) for frame in frames if isinstance(frame, dict)] if isinstance(frames, list) else []
    )
    return {
        "type": _text(item.get("type"), 200) or "Error",
        "value": _text(item.get("value"), 2000),
        "handled": _dict(item.get("mechanism")).get("handled") is not False,
        "frames": frames[-MAX_FRAMES:],
    }


def _frame(frame: dict[str, Any]) -> dict[str, Any]:
    line = frame.get("lineno")
    line = line if isinstance(line, int) and 0 < line < 10**9 else None

    def lines(name: str) -> list[str]:
        found = frame.get(name)
        return [_text(text, 200) for text in found[:5]] if isinstance(found, list) else []

    return {
        "file": _text(frame.get("filename") or frame.get("abs_path") or frame.get("module"), 300),
        "module": _text(frame.get("module"), 200),
        "function": _text(frame.get("function"), 200) or "?",
        "line": line,
        "in_app": frame.get("in_app") is not False,
        "before": lines("pre_context"),
        "code": _text(frame.get("context_line"), 200),
        "after": lines("post_context"),
        "vars": _clean(_dict(frame.get("vars"))),
    }


def _request(request: dict[str, Any]) -> dict[str, Any]:
    return {
        "method": _text(request.get("method"), 20),
        "url": _text(request.get("url"), 1000),
        "headers": _pairs(request.get("headers")),
        "data": _clean(request.get("data")),
    }


def _breadcrumb(item: dict[str, Any]) -> dict[str, str]:
    message = _text(item.get("message")) or (json.dumps(_clean(item.get("data"))) if item.get("data") else "")
    return {
        "category": _text(item.get("category") or item.get("type"), 100),
        "level": _text(item.get("level"), 20),
        "message": message[:500],
    }


def _own(frames: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Frames of the application itself, or all when none is marked."""
    return [frame for frame in frames if frame["in_app"]] or frames


def _fingerprint(event: dict[str, Any], exceptions: list[dict[str, Any]], message: str) -> str:
    """Line numbers are left out: an edit elsewhere in the file must not make a new issue."""
    parts: list[Any] = []
    for exception in exceptions:
        parts.append(exception["type"])
        if exception["frames"]:
            parts += [
                (_CHANGING.sub("#", frame["module"] or frame["file"].split("?")[0]), frame["function"])
                for frame in _own(exception["frames"])
            ]
        else:
            parts.append(_CHANGING.sub("#", exception["value"]))
    if not exceptions:
        entry = event.get("logentry")
        template = _text(entry.get("message"), 2000) if isinstance(entry, dict) else ""
        parts = [_CHANGING.sub("#", template or message)]
    chosen = event.get("fingerprint")
    if isinstance(chosen, list) and chosen:
        default = parts
        parts = [default if item in ("{{ default }}", "{{default}}") else _text(item) for item in chosen]
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()


def _shrink(content: dict[str, Any]) -> dict[str, Any]:
    """Leave out the least useful parts first, until the event fits."""

    def frames(change: Callable[[dict[str, Any]], Any]) -> None:
        for exception in content["exceptions"]:
            for frame in exception["frames"]:
                change(frame)

    def without_vars() -> None:
        frames(lambda frame: frame.update(vars={}))

    def without_foreign_code() -> None:
        frames(lambda frame: frame["in_app"] or frame.update(before=[], after=[]))

    def without_details() -> None:
        content.update(breadcrumbs=[], extra={}, user={}, tags={})
        content["request"].update(data=None, headers={})

    def only_the_end() -> None:
        content["exceptions"] = content["exceptions"][-1:]
        for exception in content["exceptions"]:
            exception["frames"] = exception["frames"][-10:]
        frames(lambda frame: frame.update(before=[], after=[]))

    for step in (without_vars, without_foreign_code, without_details, only_the_end):
        if len(json.dumps(content, ensure_ascii=False).encode()) <= MAX_BYTES:
            break
        step()
    return content
