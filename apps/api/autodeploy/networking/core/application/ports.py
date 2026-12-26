from typing import Protocol

from autodeploy.deployments.core.domain.repository import IDeploymentRepository
from autodeploy.networking.core.domain.entities import DnsRecord
from autodeploy.networking.core.domain.repository import IDomainRepository
from autodeploy.networking.core.domain.settings import CloudflareAccount
from autodeploy.projects.core.domain.repository import IApplicationRepository
from autodeploy.shared.core.application.ports.uow import IUnitOfWork


class IDomainsUnitOfWork(IUnitOfWork, Protocol):
    """All that adding and removing domains needs, so other modules' units of work fit too."""

    @property
    def domains(self) -> IDomainRepository: ...


class INetworkingUnitOfWork(IDomainsUnitOfWork, Protocol):
    @property
    def applications(self) -> IApplicationRepository: ...
    @property
    def deployments(self) -> IDeploymentRepository: ...


class IRoutes(Protocol):
    """What the reverse proxy serves, by owner."""

    def publish(self, owner: str, hosts: list[tuple[str, bool]], url: str) -> None:
        """Route `hosts` (hostname, https) to `url`."""
        ...

    def publish_platform(self, domain: str | None, verified: bool) -> None:
        """The panel. Until its domain is verified it answers on any host no application claims."""
        ...

    def remove(self, owner: str) -> None: ...
    def keep_only(self, owners: set[str]) -> None: ...


class IDomainVerifier(Protocol):
    def fingerprint(self) -> str:
        """Identifies this installation without revealing anything."""
        ...

    async def check(self, hostname: str, server_ip: str | None) -> str:
        """Empty when the hostname leads here, otherwise what is wrong."""
        ...


class IDnsProvider(Protocol):
    async def check_token(self, token: str) -> None:
        """Raises when the token does not work."""
        ...

    async def create_record(
        self, account: CloudflareAccount, hostname: str, address: str
    ) -> DnsRecord | None:
        """None when the record is correct already, or the account does not manage this domain."""
        ...

    async def delete_record(self, account: CloudflareAccount, record: DnsRecord) -> None: ...
