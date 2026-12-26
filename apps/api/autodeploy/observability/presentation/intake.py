"""Receives errors from Sentry SDKs. Public: the key in the DSN is the only login."""

import re
from uuid import UUID

from fastapi import APIRouter, Request, Response

from autodeploy.observability.core.application.commands import RecordErrorsCommand
from autodeploy.observability.core.application.exceptions import TooManyErrors, WrongErrorKey
from autodeploy.observability.core.application.services import is_error_key
from autodeploy.observability.infrastructure.envelope import RateLimit, read_body, read_events
from autodeploy.observability.presentation import providers
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.shared.infrastructure.crypto import get_cipher

router = APIRouter(include_in_schema=False)
_limit = RateLimit()

_HEADERS = {
    # Browsers send errors from the applications' own domains.
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Expose-Headers": "X-Sentry-Rate-Limits, Retry-After",
}
# Asks SDKs to stop sending for an hour what is not stored here anyway.
_UNUSED = "3600:transaction;span;session;profile;replay;monitor;log_item;attachment:organization"


@router.post("/api/{number}/envelope/")
async def receive(number: str, request: Request, handler: providers.RecordErrors) -> Response:
    application_id = _authorize(number, request)
    body = await read_body(request.stream(), request.headers.get("content-encoding", ""))
    events = read_events(body)
    try:
        _limit.take(application_id, len(events))
    except TooManyErrors:
        return Response(status_code=429, headers={**_HEADERS, "Retry-After": "60"})
    if events:
        await handler.handle(RecordErrorsCommand(application_id, events))
    return Response(
        "{}", media_type="application/json", headers={**_HEADERS, "X-Sentry-Rate-Limits": _UNUSED}
    )


def _authorize(number: str, request: Request) -> ApplicationID:
    """Before the body is read."""
    header = re.search(r"sentry_key=([^,\s]+)", request.headers.get("x-sentry-auth", ""))
    key = header[1] if header else request.query_params.get("sentry_key", "")
    if not re.fullmatch(r"[0-9]{1,39}", number) or int(number) >= 2**128:
        raise WrongErrorKey("Wrong DSN")
    id = ApplicationID(UUID(int=int(number)))
    if not is_error_key(get_cipher(), id, key):
        raise WrongErrorKey("Wrong DSN")
    return id
