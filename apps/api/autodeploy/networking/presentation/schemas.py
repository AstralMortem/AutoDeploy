from uuid import UUID

from pydantic import BaseModel, Field

from autodeploy.networking.core.application.commands import AddDomainCommand, ConnectCloudflareCommand
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.shared.presentation.http.schemas import Hostname, Response


class DomainIn(BaseModel):
    hostname: Hostname | None = Field(
        default=None,
        description="Null: generate one under the applications domain",
        examples=["app.example.com"],
    )
    https: bool = Field(default=True, description="Get a certificate from Let's Encrypt and redirect HTTP")

    def to_dto(self, application_id: UUID) -> AddDomainCommand:
        return AddDomainCommand(
            application_id=ApplicationID(application_id), hostname=self.hostname, https=self.https
        )


class DomainOut(Response):
    id: UUID
    hostname: str
    https: bool
    verified: bool = Field(description="The domain leads to this server")
    message: str | None = Field(description="What is still wrong. Null: nothing")


class CloudflareIn(BaseModel):
    token: str = Field(
        min_length=10,
        max_length=200,
        description="A Cloudflare API token that may edit DNS records. Write-only",
    )
    proxied: bool = Field(default=False, description="Send the traffic of new records through Cloudflare")

    def to_dto(self) -> ConnectCloudflareCommand:
        return ConnectCloudflareCommand(token=self.token, proxied=self.proxied)


class CloudflareStatus(Response):
    connected: bool
    proxied: bool = False
