"""structlog configuration for the observability stack.

Drop-in structured logging for any Python service that ships to this stack. It:

  * renders every log line as one JSON object on stdout (collected by Alloy's
    Docker log source),
  * injects the active OpenTelemetry ``trace_id`` / ``span_id`` into each line so
    Grafana can pivot from a log to its trace,
  * routes stdlib logging (uvicorn, third-party libs) through the same JSON
    renderer, so the whole container speaks one log format.

Call :func:`configure_logging` once, as early as possible (before creating the
app / any loggers). Then use ``structlog.get_logger()`` anywhere.

The JSON keys (``timestamp``, ``level``, ``logger``, ``event``/``message``,
``trace_id``, ``span_id``) match what Alloy's ``stage.json`` extracts — keep them
stable if you change this file.
"""

from __future__ import annotations

import logging
import sys

import structlog
from opentelemetry import trace


def _add_trace_context(logger, method_name, event_dict):
    """structlog processor: attach the active span's trace_id / span_id.

    Emitted as 32-/16-hex-char strings (matching the OTLP wire format Tempo
    uses) or empty strings when there is no active span, so the JSON shape stays
    stable for Alloy's json parse stage.
    """
    span = trace.get_current_span()
    ctx = span.get_span_context() if span else None
    if ctx and ctx.is_valid:
        event_dict["trace_id"] = format(ctx.trace_id, "032x")
        event_dict["span_id"] = format(ctx.span_id, "016x")
    else:
        event_dict["trace_id"] = ""
        event_dict["span_id"] = ""
    return event_dict


def _rename_event_to_message(logger, method_name, event_dict):
    """Loki/Grafana convention: the human text lives under ``message``."""
    if "event" in event_dict:
        event_dict["message"] = event_dict.pop("event")
    return event_dict


def configure_logging(level: int | str = logging.INFO) -> None:
    """Configure structlog + stdlib logging to emit JSON to stdout.

    Idempotent enough for app startup; safe to call once. ``level`` accepts a
    logging level int or name (e.g. ``"DEBUG"``).
    """
    if isinstance(level, str):
        level = logging.getLevelName(level.upper())

    # Processors shared by structlog-native and stdlib-routed records. Order
    # matters: context/level/timestamp first, then trace ids, then rename, then
    # the final JSON render is applied by the formatter below.
    shared_processors = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        _add_trace_context,
        _rename_event_to_message,
    ]

    structlog.configure(
        processors=[
            *shared_processors,
            # Hand off to the stdlib formatter so structlog and stdlib logs share
            # one rendering path.
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.make_filtering_bound_logger(level),
        cache_logger_on_first_use=True,
    )

    # Route stdlib logging (uvicorn, libraries) through structlog's renderer.
    formatter = structlog.stdlib.ProcessorFormatter(
        # These run only on records that came from stdlib logging.
        foreign_pre_chain=shared_processors,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.processors.JSONRenderer(),
        ],
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)

    # Let uvicorn's loggers propagate to root instead of using their own handlers,
    # so their output is JSON too.
    for name in ("uvicorn", "uvicorn.access", "uvicorn.error"):
        lg = logging.getLogger(name)
        lg.handlers[:] = []
        lg.propagate = True
