from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from autodeploy.identity.core.domain.entities import ApiToken, Session, User
from autodeploy.identity.core.domain.ids import SessionID, UserID
from autodeploy.shared.core.application.queries import Query, QueryResultDTO


@dataclass(slots=True, frozen=True)
class GetSetupStateQuery(Query):
    pass


@dataclass(slots=True, frozen=True)
class GetSessionQuery(Query):
    token: str | None = field(repr=False)


@dataclass(slots=True, frozen=True)
class ListUsersQuery(Query):
    pass


@dataclass(slots=True, frozen=True)
class ListApiTokensQuery(Query):
    user_id: UserID


@dataclass(slots=True, frozen=True)
class GetSettingsQuery(Query):
    pass


@dataclass(slots=True, frozen=True)
class SetupStateResultDTO(QueryResultDTO):
    needed: bool
    platform_name: str


@dataclass(slots=True, frozen=True)
class UserResultDTO(QueryResultDTO):
    id: UUID
    email: str
    role: str
    created_at: datetime

    @classmethod
    def from_entity(cls, user: User) -> UserResultDTO:
        return cls(id=user.id.value, email=user.email.value, role=user.role.value, created_at=user.created_at)


@dataclass(slots=True, frozen=True)
class SessionResultDTO(QueryResultDTO):
    session_id: SessionID
    user_id: UserID
    user: UserResultDTO

    @classmethod
    def from_entity(cls, session: Session) -> SessionResultDTO:
        return cls(
            session_id=session.id, user_id=session.user.id, user=UserResultDTO.from_entity(session.user)
        )


@dataclass(slots=True, frozen=True)
class ApiTokenResultDTO(QueryResultDTO):
    id: UUID
    name: str
    read_only: bool
    expires_at: datetime | None
    last_used_at: datetime | None
    created_at: datetime
    user: UserResultDTO

    @classmethod
    def from_entity(cls, token: ApiToken) -> ApiTokenResultDTO:
        return cls(
            id=token.id.value,
            name=token.name,
            read_only=token.read_only,
            expires_at=token.expires_at,
            last_used_at=token.last_used_at,
            created_at=token.created_at,
            user=UserResultDTO.from_entity(token.user),
        )
