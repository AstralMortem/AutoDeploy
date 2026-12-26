from typing import Annotated

from fastapi import Depends, Request

from autodeploy.core.db import Db
from autodeploy.core.errors import ForbiddenError, UnauthorizedError
from autodeploy.identity.models import Session, User
from autodeploy.identity.service import find_session

COOKIE = "autodeploy_session"


async def current_session(request: Request, db: Db) -> Session:
    token = request.cookies.get(COOKIE)
    found = await find_session(db, token) if token else None
    if found is None:
        raise UnauthorizedError("Sign in first")
    return found


CurrentSession = Annotated[Session, Depends(current_session)]


async def current_user(request: Request, session: CurrentSession) -> User:
    request.state.email = session.user.email  # for the audit log
    return session.user


CurrentUser = Annotated[User, Depends(current_user)]


async def require_admin(user: CurrentUser) -> User:
    if user.role != "admin":
        raise ForbiddenError("Administrators only")
    return user


AdminUser = Annotated[User, Depends(require_admin)]
