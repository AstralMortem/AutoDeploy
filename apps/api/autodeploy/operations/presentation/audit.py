from fastapi import Request, Response
from starlette.middleware.base import RequestResponseEndpoint

from autodeploy.operations.core.application.commands import RecordAuditCommand
from autodeploy.operations.core.application.handlers.history import RecordAuditCommandHandler
from autodeploy.shared.presentation.http.app import UNSAFE
from autodeploy.unit_of_work import SAUnitOfWork


async def audit(request: Request, call_next: RequestResponseEndpoint) -> Response:
    """Middleware: keep who changed what. Requests without a user are not recorded."""
    response = await call_next(request)
    if request.method in UNSAFE and (email := getattr(request.state, "email", None)):
        command = RecordAuditCommand(
            email=email,
            ip=request.client.host if request.client else "unknown",
            method=request.method,
            path=request.url.path,
            status=response.status_code,
        )
        await RecordAuditCommandHandler(SAUnitOfWork()).handle(command)
    return response
