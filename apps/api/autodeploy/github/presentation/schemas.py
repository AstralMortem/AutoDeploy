from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from autodeploy.github.core.application.commands import FinishManifestCommand
from autodeploy.shared.presentation.http.schemas import Response


class InstallationOut(Response):
    id: int
    account: str
    suspended: bool


class EventOut(Response):
    delivery_id: str = Field(description="GitHub's id of the webhook")
    event: str = Field(description="GitHub's name of it", examples=["push"])
    repository: str | None
    result: str = Field(description="What it led to")
    created_at: datetime


class GitHubStatus(Response):
    connected: bool
    name: str | None = Field(default=None, description="Of the GitHub App")
    html_url: str | None = Field(default=None, description="The App on GitHub")
    install_url: str | None = Field(default=None, description="Where to install the App on more accounts")
    installations: list[InstallationOut] = Field(default=[])
    events: list[EventOut] = Field(default=[], description="The newest 20 webhooks")


class Manifest(Response):
    """The browser posts `manifest` to `url`; GitHub then shows a one-click confirmation."""

    url: str = Field(description="Post `manifest` here as a form field")
    manifest: dict[str, Any] = Field(description="The settings of the GitHub App")


class CodeIn(BaseModel):
    code: str = Field(
        max_length=200, description="The `code` in the address that GitHub sent the browser back to"
    )
    state: str = Field(max_length=200, description="The `state` in the same address")

    def to_dto(self) -> FinishManifestCommand:
        return FinishManifestCommand(code=self.code, state=self.state)


class RepositoryOut(Response):
    installation_id: int = Field(description="Use it together with `full_name` to create an application")
    full_name: str = Field(description="Owner and name", examples=["octocat/hello-world"])
    private: bool
    default_branch: str


class CommitOut(Response):
    sha: str = Field(description="Full commit id")
    message: str
    author: str
    date: datetime
