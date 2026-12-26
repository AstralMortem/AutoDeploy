from dataclasses import dataclass

from autodeploy.shared.core.domain.settings import SettingsDocument


@dataclass(slots=True, frozen=True)
class PlatformSettings(SettingsDocument):
    KEY = "platform"

    platform_name: str = "AutoDeploy"
    # Where this panel is served. Empty: plain HTTP on the server's IP.
    platform_domain: str | None = None
    # Applications get <app>-<environment>.<apps_domain>; needs a wildcard DNS record.
    apps_domain: str | None = None
    server_ip: str | None = None
