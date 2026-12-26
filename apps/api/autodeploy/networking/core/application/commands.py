from dataclasses import dataclass, field

from autodeploy.networking.core.domain.entities import DnsRecord
from autodeploy.networking.core.domain.ids import DomainID
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.shared.core.application.commands import Command


@dataclass(slots=True, frozen=True)
class AddDomainCommand(Command):
    application_id: ApplicationID
    hostname: str | None  # None: generate one
    https: bool


@dataclass(slots=True, frozen=True)
class RemoveDomainCommand(Command):
    domain_id: DomainID


@dataclass(slots=True, frozen=True)
class ConnectCloudflareCommand(Command):
    token: str = field(repr=False)
    proxied: bool


@dataclass(slots=True, frozen=True)
class DisconnectCloudflareCommand(Command):
    pass


@dataclass(slots=True, frozen=True)
class SetUpDomainCommand(Command):
    domain_id: DomainID


@dataclass(slots=True, frozen=True)
class CleanUpDomainCommand(Command):
    application_id: ApplicationID
    record: DnsRecord | None


@dataclass(slots=True, frozen=True)
class VerifyPendingDomainsCommand(Command):
    pass


@dataclass(slots=True, frozen=True)
class ReconcileRoutesCommand(Command):
    pass


@dataclass(slots=True, frozen=True)
class SyncPlatformRoutesCommand(Command):
    pass
