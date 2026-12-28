"""Who is calling. The only part of this module's presentation that other modules depend on."""

from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from autodeploy.identity.core.application.commands import UseApiTokenCommand
from autodeploy.identity.core.application.exceptions import AdminRequired, ReadOnlyApiToken
from autodeploy.identity.core.application.queries import GetSessionQuery, SessionResultDTO, UserResultDTO
from autodeploy.identity.core.domain.access import Access
from autodeploy.identity.core.domain.enums import Role
from autodeploy.identity.presentation.providers import GetSession, UseApiToken
from autodeploy.shared.presentation.http.app import UNSAFE

COOKIE = "autodeploy_session"


async def current_session(request: Request, handler: GetSession) -> SessionResultDTO:
    """A browser. API tokens are not enough: what needs this could outlive a revoked token."""
    return await handler.handle(GetSessionQuery(token=request.cookies.get(COOKIE)))


CurrentSession = Annotated[SessionResultDTO, Depends(current_session)]


_scheme = HTTPBearer(
    auto_error=False,
    scheme_name="ApiToken",
    bearerFormat="ad_...",
    description="An API token from the panel, under Account.",
)
Bearer = Annotated[HTTPAuthorizationCredentials | None, Depends(_scheme)]


async def current_user(
    request: Request, bearer: Bearer, get_session: GetSession, use_token: UseApiToken
) -> UserResultDTO:
    """Also refuses what is in the path when the user has no access to its project (autodeploy/access.py)."""
    user = await _signed_in(request, bearer, get_session, use_token)
    request.state.access = await request.app.state.authorize(request, user)
    return user


async def _signed_in(
    request: Request,
    bearer: HTTPAuthorizationCredentials | None,
    get_session: GetSession,
    use_token: UseApiToken,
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


async def current_access(request: Request, user: CurrentUser) -> Access:
    """For lists over all projects: they have to leave out what the user may not see."""
    access: Access = request.state.access
    return access


CurrentAccess = Annotated[Access, Depends(current_access)]


async def require_admin(user: CurrentUser) -> UserResultDTO:
    if user.role != Role.ADMIN:
        raise AdminRequired("Administrators only")
    return user
