"""Connecting the GitHub App, and reading from it."""

import hmac
import secrets
from urllib.parse import quote

from autodeploy.github.core.application.commands import (
    DisconnectCommand,
    FinishManifestCommand,
    ManifestResultDTO,
    StartManifestCommand,
    SyncInstallationsCommand,
)
from autodeploy.github.core.application.exceptions import (
    InstallationUnavailable,
    InvalidState,
    NoPlatformDomain,
)
from autodeploy.github.core.application.ports import GitHubRepository, IGitHubClient, IGitHubUnitOfWork
from autodeploy.github.core.application.queries import (
    CommitDTO,
    GetGitHubStatusQuery,
    GitHubStatusDTO,
    InstallationDTO,
    ListBranchesQuery,
    ListCommitsQuery,
    ListRepositoriesQuery,
    RepositoryDTO,
    WebhookEventDTO,
)
from autodeploy.github.core.domain.entities import InstallationID
from autodeploy.github.core.domain.settings import GitHubApp, ManifestState
from autodeploy.identity.core.domain.settings import PlatformSettings
from autodeploy.shared.core.application.handlers import CommandHandler, QueryHandler
from autodeploy.shared.core.application.ports.cipher import ICipher

RECENT_EVENTS = 20


class GetGitHubStatusQueryHandler(QueryHandler[GetGitHubStatusQuery, GitHubStatusDTO]):
    def __init__(self, uow: IGitHubUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, query: GetGitHubStatusQuery) -> GitHubStatusDTO:
        async with self._uow:
            app = await self._uow.settings.get(GitHubApp)
            if app is None:
                return GitHubStatusDTO(connected=False)
            installations = await self._uow.installations.list_all()
            events = await self._uow.webhook_events.list_newest(RECENT_EVENTS)
        return GitHubStatusDTO(
            connected=True,
            name=app.name,
            html_url=app.html_url,
            install_url=f"{app.html_url}/installations/new",
            installations=[InstallationDTO.from_entity(item) for item in installations],
            events=[WebhookEventDTO.from_entity(event) for event in events],
        )


class StartManifestCommandHandler(CommandHandler[StartManifestCommand, ManifestResultDTO]):
    def __init__(self, uow: IGitHubUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: StartManifestCommand) -> ManifestResultDTO:
        state = secrets.token_urlsafe(24)
        async with self._uow:
            settings = await self._uow.settings.get(PlatformSettings) or PlatformSettings()
            if not settings.platform_domain:
                raise NoPlatformDomain(
                    "Set the panel domain in Settings first: GitHub has to reach this server"
                )
            await self._uow.settings.put(ManifestState(value=state))
            await self._uow.commit()
        base = f"https://{settings.platform_domain}"
        owner = f"organizations/{quote(cmd.organization, safe='')}/" if cmd.organization else ""
        return ManifestResultDTO(
            url=f"https://github.com/{owner}settings/apps/new?state={state}",
            manifest={
                # Names are unique across GitHub.
                "name": f"{settings.platform_name[:24]} {secrets.token_hex(3)}",
                "url": base,
                "hook_attributes": {"url": f"{base}/api/v1/github/webhook"},
                "redirect_url": f"{base}/github",
                "setup_url": f"{base}/github",
                "setup_on_update": True,
                "public": False,
                "default_permissions": {
                    "contents": "read",
                    "metadata": "read",
                    "pull_requests": "read",
                    "deployments": "write",
                    "checks": "write",
                },
                "default_events": ["push", "pull_request", "repository"],
            },
        )


class FinishManifestCommandHandler(CommandHandler[FinishManifestCommand, None]):
    def __init__(self, uow: IGitHubUnitOfWork, github: IGitHubClient, cipher: ICipher) -> None:
        self._uow = uow
        self._github = github
        self._cipher = cipher

    async def handle(self, cmd: FinishManifestCommand) -> None:
        async with self._uow:
            expected = await self._uow.settings.get(ManifestState)
        if expected is None or not hmac.compare_digest(expected.value.encode(), cmd.state.encode()):
            raise InvalidState("This GitHub setup link is not valid any more. Start again")
        created = await self._github.convert_manifest(cmd.code)
        app = GitHubApp(
            id=created.id,
            slug=created.slug,
            name=created.name,
            html_url=created.html_url,
            private_key=self._cipher.encrypt(created.private_key),
            webhook_secret=self._cipher.encrypt(created.webhook_secret),
        )
        async with self._uow:
            await self._uow.settings.put(app)
            await self._uow.settings.delete(ManifestState)
            await self._uow.commit()


class DisconnectCommandHandler(CommandHandler[DisconnectCommand, None]):
    """Forget the App. Deleting it on GitHub is up to the owner; applications keep their settings."""

    def __init__(self, uow: IGitHubUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: DisconnectCommand) -> None:
        async with self._uow:
            await self._uow.settings.delete(GitHubApp)
            await self._uow.installations.keep_only(set())
            await self._uow.commit()


class SyncInstallationsCommandHandler(CommandHandler[SyncInstallationsCommand, None]):
    def __init__(self, uow: IGitHubUnitOfWork, github: IGitHubClient) -> None:
        self._uow = uow
        self._github = github

    async def handle(self, cmd: SyncInstallationsCommand) -> None:
        current = await self._github.installations()
        async with self._uow:
            await self._uow.installations.keep_only({item.id for item in current})
            for item in current:
                await self._uow.installations.save(item)
            await self._uow.commit()


class ListRepositoriesQueryHandler(QueryHandler[ListRepositoriesQuery, list[RepositoryDTO]]):
    def __init__(self, uow: IGitHubUnitOfWork, github: IGitHubClient) -> None:
        self._uow = uow
        self._github = github

    async def handle(self, query: ListRepositoriesQuery) -> list[RepositoryDTO]:
        async with self._uow:
            installations = await self._uow.installations.list_all()
        return [
            repository
            for installation in installations
            if not installation.suspended
            for repository in await self._github.repositories(installation.id.value)
        ]


class _InstallationQueries:
    def __init__(self, uow: IGitHubUnitOfWork, github: IGitHubClient) -> None:
        self._uow = uow
        self._github = github

    async def _repository(self, id: InstallationID, name: str) -> GitHubRepository:
        async with self._uow:
            installation = await self._uow.installations.get(id)
        if installation is None:
            raise InstallationUnavailable("This GitHub installation is not connected")
        if installation.suspended:
            raise InstallationUnavailable("This GitHub installation is suspended")
        return GitHubRepository(installation_id=id.value, name=name)


class ListBranchesQueryHandler(_InstallationQueries, QueryHandler[ListBranchesQuery, list[str]]):
    async def handle(self, query: ListBranchesQuery) -> list[str]:
        return await self._github.branches(await self._repository(query.installation_id, query.repository))


class ListCommitsQueryHandler(_InstallationQueries, QueryHandler[ListCommitsQuery, list[CommitDTO]]):
    async def handle(self, query: ListCommitsQuery) -> list[CommitDTO]:
        repository = await self._repository(query.installation_id, query.repository)
        return await self._github.commits(repository, query.branch)
