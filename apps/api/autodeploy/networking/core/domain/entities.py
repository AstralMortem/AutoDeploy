import secrets
from dataclasses import dataclass
from datetime import datetime

from autodeploy.networking.core.domain.ids import DomainID
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.shared.core.domain import clock
from autodeploy.shared.core.domain.entities import IDEntity

MAX_LABEL = 63


@dataclass(slots=True, frozen=True)
class DnsRecord:
    zone: str
    id: str


@dataclass(slots=True, eq=False)
class Domain(IDEntity[DomainID]):
    application_id: ApplicationID
    hostname: str
    https: bool
    created_at: datetime
    # True once a request to the hostname provably reached this server. Until then no certificate is
    # requested: failed attempts count against Let's Encrypt's limits.
    verified: bool = False
    message: str | None = None
    # Only a record this platform created, so it never deletes anybody else's.
    record: DnsRecord | None = None

    @classmethod
    def create(cls, *, application_id: ApplicationID, hostname: str, https: bool) -> Domain:
        return cls(
            id=DomainID(),
            application_id=application_id,
            hostname=hostname,
            https=https,
            created_at=clock.now(),
        )

    @property
    def url(self) -> str:
        return f"{'https' if self.https else 'http'}://{self.hostname}"

    def report(self, problem: str) -> None:
        """The result of a check. Empty: the hostname leads here."""
        self.verified, self.message = not problem, problem or None

    def explain(self, message: str) -> None:
        self.message = message

    def own_record(self, record: DnsRecord) -> None:
        self.record = record


def unique_label(label: str) -> str:
    return f"{label[: MAX_LABEL - 7].rstrip('-')}-{secrets.token_hex(3)}"
