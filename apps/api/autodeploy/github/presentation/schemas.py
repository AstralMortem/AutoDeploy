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
    delivery_id: str
    event: str
    repository: str | None
    result: str
    created_at: datetime


class GitHubStatus(Response):
    connected: bool
    name: str | None = None
    html_url: str | None = None
    install_url: str | None = None
    installations: list[InstallationOut] = Field(default=[])
    events: list[EventOut] = Field(default=[])


class Manifest(Response):
    """The browser posts `manifest` to `url`; GitHub then shows a one-click confirmation."""

    url: str
    manifest: dict[str, Any]


class CodeIn(BaseModel):
    code: str = Field(max_length=200)
    state: str = Field(max_length=200)

    def to_dto(self) -> FinishManifestCommand:
        return FinishManifestCommand(code=self.code, state=self.state)


class RepositoryOut(Response):
    installation_id: int
    full_name: str
    private: bool
    default_branch: str


class CommitOut(Response):
    sha: str
    message: str
    author: str
    date: datetime
