from dataclasses import dataclass
from datetime import datetime, timedelta

from autodeploy.identity.core.domain.enums import Role
from autodeploy.identity.core.domain.ids import ApiTokenID, SessionID, UserID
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


@dataclass(slots=True, eq=False)
class ApiToken(IDEntity[ApiTokenID]):
    """Acts as its owner, with the role the owner has at that moment."""

    name: str
    token_hash: str
    user: User
    read_only: bool
    expires_at: datetime | None
    last_used_at: datetime | None
    created_at: datetime

    @classmethod
    def create(
        cls, *, name: str, token: str, user: User, read_only: bool, lifetime: timedelta | None
    ) -> ApiToken:
        now = clock.now()
        return cls(
            id=ApiTokenID(),
            name=name,
            token_hash=digest(token),
            user=user,
            read_only=read_only,
            expires_at=now + lifetime if lifetime else None,
            last_used_at=None,
            created_at=now,
        )
