from uuid import UUID

from pydantic import BaseModel, Field

from autodeploy.networking.core.application.commands import AddDomainCommand, ConnectCloudflareCommand
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.shared.presentation.http.schemas import Hostname, Response


class DomainIn(BaseModel):
    hostname: Hostname | None = None  # empty: generate one
    https: bool = True

    def to_dto(self, application_id: UUID) -> AddDomainCommand:
        return AddDomainCommand(
            application_id=ApplicationID(application_id), hostname=self.hostname, https=self.https
        )


class DomainOut(Response):
    id: UUID
    hostname: str
    https: bool
    verified: bool
    message: str | None


class CloudflareIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    proxied: bool = False

    def to_dto(self) -> ConnectCloudflareCommand:
        return ConnectCloudflareCommand(token=self.token, proxied=self.proxied)


class CloudflareStatus(Response):
    connected: bool
    proxied: bool = False
