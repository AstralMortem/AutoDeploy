from dataclasses import dataclass, field

from autodeploy.shared.core.domain.settings import SettingsDocument


@dataclass(slots=True, frozen=True)
class CloudflareAccount(SettingsDocument):
    KEY = "cloudflare"

    token: str = field(repr=False)  # encrypted
    proxied: bool = False


@dataclass(slots=True, frozen=True)
class DomainStatus(SettingsDocument):
    """Whether a domain of the platform itself works. Stored per owner, see `key_for`."""

    KEY = "domain_status"

    domain: str
    message: str  # empty: verified

    @staticmethod
    def key_for(owner: str) -> str:
        return f"{owner}_domain_status"
