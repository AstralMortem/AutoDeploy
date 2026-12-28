"""Who is calling. The only part of this module's presentation that other modules depend on."""

from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from autodeploy.identity.core.application.commands import UseApiTokenCommand
from autodeploy.identity.core.application.exceptions import AdminRequired, ReadOnlyApiToken
from autodeploy.identity.core.application.queries import GetSessionQuery, SessionResultDTO, UserResultDTO
from autodeploy.identity.core.domain.enums import Role
from autodeploy.identity.presentation.providers import GetSession, UseApiToken
from autodeploy.shared.presentation.http.app import UNSAFE

COOKIE = "autodeploy_session"


async def current_session(request: Request, handler: GetSession) -> SessionResultDTO:
    """A browser. API tokens are not enough: what needs this could outlive a revoked token."""
    return await handler.handle(GetSessionQuery(token=request.cookies.get(COOKIE)))


CurrentSession = Annotated[SessionResultDTO, Depends(current_session)]


Bearer = Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]


async def current_user(
    request: Request, bearer: Bearer, get_session: GetSession, use_token: UseApiToken
) -> UserResultDTO:
    """A browser or an API token. `request.state.email` is for the audit log."""
    if bearer is None:
        session = await current_session(request, get_session)
        request.state.email = session.user.email
        return session.user
    token = await use_token.handle(UseApiTokenCommand(bearer.credentials))
    request.state.email = f"{token.user.email} (token {token.name})"[:320]
    if token.read_only and request.method in UNSAFE:
        raise ReadOnlyApiToken("This API token is read-only")
    return token.user


CurrentUser = Annotated[UserResultDTO, Depends(current_user)]


async def require_admin(user: CurrentUser) -> UserResultDTO:
    if user.role != Role.ADMIN:
        raise AdminRequired("Administrators only")
    return user
