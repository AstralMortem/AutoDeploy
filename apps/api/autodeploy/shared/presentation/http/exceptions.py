from collections.abc import Iterator, Mapping
from enum import StrEnum

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from autodeploy.shared.core.application.exceptions import ApplicationError, ApplicationErrorCode
from autodeploy.shared.core.domain.exceptions import DomainError, DomainErrorCode

ERROR_STATUS: dict[StrEnum, int] = {
    ApplicationErrorCode.APPLICATION_ERROR: 400,
    ApplicationErrorCode.NOT_FOUND: 404,
    ApplicationErrorCode.CONFLICT: 409,
    ApplicationErrorCode.FORBIDDEN: 403,
    ApplicationErrorCode.UNAUTHORIZED: 401,
    ApplicationErrorCode.RATE_LIMITED: 429,
    ApplicationErrorCode.UPSTREAM_FAILED: 502,
    DomainErrorCode.DOMAIN_ERROR: 400,
    DomainErrorCode.VALIDATION_ERROR: 400,
}


def _subclasses[E: Exception](cls: type[E]) -> Iterator[type[E]]:
    yield cls
    for subclass in cls.__subclasses__():
        yield from _subclasses(subclass)


def _check_complete(statuses: Mapping[StrEnum, int]) -> None:
    """The application refuses to start with an error code that has no HTTP status."""
    enums = {type(error.code) for error in _subclasses(ApplicationError)}
    enums |= {type(error.code) for error in _subclasses(DomainError)}
    if unmapped := {code for enum in enums for code in enum if code not in statuses}:
        raise RuntimeError(f"Unmapped error codes: {unmapped}")


def register_exception_handlers(app: FastAPI, *module_statuses: Mapping[StrEnum, int]) -> None:
    statuses = dict(ERROR_STATUS)
    for module_status in module_statuses:
        statuses.update(module_status)
    _check_complete(statuses)

    @app.exception_handler(ApplicationError)
    @app.exception_handler(DomainError)
    async def expected_error(_: Request, error: ApplicationError | DomainError) -> JSONResponse:
        return JSONResponse({"detail": str(error), "code": error.code}, statuses[error.code])

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, error: RequestValidationError) -> JSONResponse:
        # Leave out `input`: it echoes submitted passwords and secrets.
        fields = [
            {"field": ".".join(map(str, e["loc"][1:])), "message": e["msg"].removeprefix("Value error, ")}
            for e in error.errors()
        ]
        detail = "; ".join(f"{f['field']}: {f['message']}" if f["field"] else f["message"] for f in fields)
        return JSONResponse({"detail": detail, "fields": fields}, 422)
