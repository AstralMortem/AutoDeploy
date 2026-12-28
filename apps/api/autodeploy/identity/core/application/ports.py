from typing import Protocol

from autodeploy.identity.core.domain.repository import (
    IApiTokenRepository,
    IFailedLoginRepository,
    ISessionRepository,
    IUserRepository,
)
from autodeploy.identity.core.domain.value_objects import HashedPassword
from autodeploy.shared.core.application.ports.uow import IUnitOfWork


class IIdentityUnitOfWork(IUnitOfWork, Protocol):
    @property
    def users(self) -> IUserRepository: ...
    @property
    def sessions(self) -> ISessionRepository: ...
    @property
    def api_tokens(self) -> IApiTokenRepository: ...
    @property
    def failed_logins(self) -> IFailedLoginRepository: ...


class IHasher(Protocol):
    async def hash(self, plain: str) -> HashedPassword: ...

    async def verify(self, plain: str, hashed: HashedPassword | None) -> bool:
        """None costs the same as a real check, so response time does not reveal which accounts exist."""
        ...
