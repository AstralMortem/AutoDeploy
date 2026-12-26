"""Who is calling. The only part of this module's presentation that other modules depend on."""

from typing import Annotated

from fastapi import Depends, Request

from autodeploy.identity.core.application.exceptions import AdminRequired
from autodeploy.identity.core.application.queries import GetSessionQuery, SessionResultDTO, UserResultDTO
from autodeploy.identity.core.domain.enums import Role
from autodeploy.identity.presentation.providers import GetSession

COOKIE = "autodeploy_session"


async def current_session(request: Request, handler: GetSession) -> SessionResultDTO:
    return await handler.handle(GetSessionQuery(token=request.cookies.get(COOKIE)))


CurrentSession = Annotated[SessionResultDTO, Depends(current_session)]


async def current_user(request: Request, session: CurrentSession) -> UserResultDTO:
    request.state.email = session.user.email  # for the audit log
    return session.user


CurrentUser = Annotated[UserResultDTO, Depends(current_user)]


async def require_admin(user: CurrentUser) -> UserResultDTO:
    if user.role != Role.ADMIN:
        raise AdminRequired("Administrators only")
    return user
