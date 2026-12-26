from dataclasses import dataclass
from uuid import UUID

from autodeploy.networking.core.domain.entities import Domain
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.shared.core.application.queries import Query, QueryResultDTO


@dataclass(slots=True, frozen=True)
class ListDomainsQuery(Query):
    application_id: ApplicationID


@dataclass(slots=True, frozen=True)
class GetCloudflareStatusQuery(Query):
    pass


@dataclass(slots=True, frozen=True)
class DomainResultDTO(QueryResultDTO):
    id: UUID
    hostname: str
    https: bool
    verified: bool
    message: str | None

    @classmethod
    def from_entity(cls, domain: Domain) -> DomainResultDTO:
        return cls(
            id=domain.id.value,
            hostname=domain.hostname,
            https=domain.https,
            verified=domain.verified,
            message=domain.message,
        )


@dataclass(slots=True, frozen=True)
class CloudflareStatusDTO(QueryResultDTO):
    connected: bool
    proxied: bool
