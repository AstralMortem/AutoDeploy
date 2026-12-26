"""Minimal FastAPI demo for the observability stack.

Logging  : structlog emits structured JSON to stdout (collected by Alloy's Docker
           source). Every line carries the active trace_id / span_id so the panel
           can pivot from a log to its trace. See ``logging_config.py``.
Metrics  : prometheus-fastapi-instrumentator exposes a Prometheus /metrics
           endpoint that Alloy scrapes (set the metrics port 8000 in the
           application's settings). Pull model — the app does not push metrics.
Traces   : auto-instrumented by ``opentelemetry-instrument`` (see the Dockerfile
           CMD); spans are exported over OTLP to Alloy -> Tempo.

Graceful degradation: nothing here blocks on the observability stack. Traces are
exported by the OTel SDK in a background batch processor that swallows export
failures, /metrics is just an endpoint, and logs go to stdout — so the app starts
and serves requests normally even when the whole stack is down.
"""

import random
import time

import structlog
from fastapi import FastAPI, HTTPException
from prometheus_fastapi_instrumentator import Instrumentator

from app.logging_config import configure_logging

# Configure logging before anything else creates a logger.
configure_logging()
log = structlog.get_logger("fastapi-demo")

app = FastAPI(title="fastapi-demo")

# Expose Prometheus metrics at /metrics (default). Instruments request count,
# latency histogram, in-progress gauge, etc., labeled by handler/method/status.
Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)


@app.get("/")
def root():
    log.info("handled root request")
    return {"status": "ok", "service": "fastapi-demo"}


@app.get("/slow")
def slow():
    # Random latency so p50/p95/p99 panels show a spread.
    delay = random.uniform(0.1, 1.5)
    log.info("slow endpoint sleeping", delay_seconds=round(delay, 3))
    time.sleep(delay)
    return {"status": "ok", "slept": round(delay, 3)}


@app.get("/error")
def error():
    log.error("intentional failure on /error endpoint")
    raise HTTPException(status_code=500, detail="intentional error for testing")


@app.get("/health")
def health():
    return {"status": "healthy"}
