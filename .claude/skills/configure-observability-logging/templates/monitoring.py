"""Error tracking (AutoDeploy, or anything Sentry-compatible) + continuous profiling (Pyroscope).

Both are no-ops when their env var is unset, so local runs and tests stay quiet.
"""

import logging
import os

log = logging.getLogger("monitoring")


def configure_sentry() -> None:
    dsn = os.getenv("SENTRY_DSN")
    if not dsn:
        return
    import sentry_sdk
    from sentry_sdk.integrations.logging import LoggingIntegration

    sentry_sdk.init(
        dsn=dsn,
        environment=os.getenv("SENTRY_ENVIRONMENT") or os.getenv("ENVIRONMENT", "dev"),
        release=os.getenv("SENTRY_RELEASE") or None,
        traces_sample_rate=0.0,  # traces go to Tempo via OTel, not here
        # Logs stay breadcrumbs only; the framework integration captures exceptions,
        # so error logs don't create duplicate events.
        integrations=[LoggingIntegration(level=logging.INFO, event_level=None)],
        include_local_variables=False,  # frame locals often hold secrets
    )
    log.info("sentry initialised")


def configure_profiling(service_name: str) -> None:
    # Call after fork (per gunicorn / Celery worker): the sampler thread isn't inherited.
    address = os.getenv("PYROSCOPE_SERVER_ADDRESS")
    if not address:
        return
    import pyroscope

    pyroscope.configure(
        application_name=service_name,
        server_address=address,
        tags={"env": os.getenv("ENVIRONMENT", "dev")},
    )
    log.info("pyroscope initialised")
