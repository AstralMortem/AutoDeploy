from dataclasses import dataclass
from datetime import datetime, timedelta

from autodeploy.identity.core.domain.enums import Role
from autodeploy.identity.core.domain.ids import SessionID, UserID
from autodeploy.identity.core.domain.tokens import digest
from autodeploy.identity.core.domain.value_objects import Email, HashedPassword
from autodeploy.shared.core.domain import clock
from autodeploy.shared.core.domain.entities import IDEntity

SESSION_LIFETIME = timedelta(days=30)


@dataclass(slots=True, eq=False)
class User(IDEntity[UserID]):
    email: Email
    password: HashedPassword
    role: Role
    created_at: datetime

    @classmethod
    def create(cls, *, email: Email, password: HashedPassword, role: Role) -> User:
        return cls(id=UserID(), email=email, password=password, role=role, created_at=clock.now())

    @property
    def is_admin(self) -> bool:
        return self.role is Role.ADMIN

    def change_password(self, password: HashedPassword) -> None:
        self.password = password

    def change_role(self, role: Role) -> None:
        self.role = role


@dataclass(slots=True, eq=False)
class Session(IDEntity[SessionID]):
    token_hash: str
    user: User
    expires_at: datetime

    @classmethod
    def create(cls, *, token: str, user: User) -> Session:
        return cls(
            id=SessionID(), token_hash=digest(token), user=user, expires_at=clock.now() + SESSION_LIFETIME
        )
