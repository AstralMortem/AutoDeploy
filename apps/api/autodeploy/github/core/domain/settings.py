from dataclasses import dataclass, field

from autodeploy.shared.core.domain.settings import SettingsDocument


@dataclass(slots=True, frozen=True)
class GitHubApp(SettingsDocument):
    KEY = "github_app"

    id: int
    slug: str
    name: str
    html_url: str
    private_key: str = field(repr=False)  # encrypted
    webhook_secret: str = field(repr=False)  # encrypted


@dataclass(slots=True, frozen=True)
class ManifestState(SettingsDocument):
    """Proves that the browser coming back from GitHub is the one that was sent there."""

    KEY = "github_state"

    value: str = field(repr=False)
