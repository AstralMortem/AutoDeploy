import base64
import time
from collections.abc import AsyncIterator
from datetime import datetime
from functools import lru_cache
from typing import Any
from urllib.parse import quote

import httpx
import jwt

from autodeploy.github.core.application.exceptions import GitHubFailed, GitHubNotFound, NotConnected
from autodeploy.github.core.application.ports import (
    AppRegistration,
    CheckReport,
    DeploymentReport,
    GitHubRepository,
    IGitHubClient,
)
from autodeploy.github.core.application.queries import CommitDTO, RepositoryDTO
from autodeploy.github.core.domain.entities import Installation, InstallationID
from autodeploy.github.core.domain.settings import GitHubApp
from autodeploy.shared.core.application.ports.cipher import ICipher
from autodeploy.shared.infrastructure.config import get_config
from autodeploy.shared.infrastructure.crypto import get_cipher
from autodeploy.shared.infrastructure.db.session import session_scope
from autodeploy.shared.infrastructure.db.settings import SASettingsStore


class GitHubClient(IGitHubClient):
    def __init__(self, api_url: str, cipher: ICipher) -> None:
        self._api_url = api_url
        self._cipher = cipher
        # Installation tokens live for an hour. Memory only: they are never stored.
        self._tokens: dict[int, tuple[str, float]] = {}

    async def call(self, method: str, path: str, token: str | None = None, **options: Any) -> Any:
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            async with httpx.AsyncClient(base_url=self._api_url, timeout=20) as http:
                response = await http.request(method, path, headers=headers, **options)
        except httpx.HTTPError as error:
            raise GitHubFailed(f"GitHub is not reachable: {type(error).__name__}") from error
        if response.is_error:
            try:
                message = response.json().get("message", "")
            except ValueError:
                message = ""
            failure = GitHubNotFound if response.status_code == 404 else GitHubFailed
            raise failure(f"GitHub answered {response.status_code}: {message}")
        return response.json() if response.content else None

    async def _app_token(self) -> str:
        async with session_scope() as session:
            app = await SASettingsStore(session).get(GitHubApp)
        if app is None:
            raise NotConnected("GitHub is not connected yet")
        now = int(time.time())
        claims = {"iat": now - 60, "exp": now + 540, "iss": str(app.id)}
        return jwt.encode(claims, self._cipher.decrypt(app.private_key), algorithm="RS256")

    async def installation_token(self, installation_id: int) -> str:
        token, expires = self._tokens.get(installation_id, ("", 0.0))
        if expires < time.time() + 600:
            path = f"/app/installations/{installation_id}/access_tokens"
            token = (await self.call("POST", path, await self._app_token()))["token"]
            self._tokens[installation_id] = (token, time.time() + 3600)
        return token

    async def _pages(
        self, path: str, installation_id: int, key: str | None = None
    ) -> AsyncIterator[dict[str, Any]]:
        token = await self.installation_token(installation_id)
        for page in range(1, 11):  # at most 1000 entries
            data = await self.call("GET", path, token, params={"per_page": 100, "page": page})
            items = data[key] if key else data
            for item in items:
                yield item
            if len(items) < 100:
                return

    async def convert_manifest(self, code: str) -> AppRegistration:
        data = await self.call("POST", f"/app-manifests/{quote(code, safe='')}/conversions")
        return AppRegistration(
            id=data["id"],
            slug=data["slug"],
            name=data["name"],
            html_url=data["html_url"],
            private_key=data["pem"],
            webhook_secret=data["webhook_secret"],
        )

    async def installations(self) -> list[Installation]:
        token = await self._app_token()
        return [
            Installation(
                id=InstallationID(item["id"]),
                account=item["account"]["login"],
                suspended=bool(item["suspended_at"]),
            )
            for item in await self.call("GET", "/app/installations", token, params={"per_page": 100})
        ]

    async def repositories(self, installation_id: int) -> list[RepositoryDTO]:
        return [
            RepositoryDTO(
                installation_id=installation_id,
                full_name=item["full_name"],
                private=item["private"],
                default_branch=item["default_branch"],
            )
            async for item in self._pages("/installation/repositories", installation_id, "repositories")
        ]

    async def branches(self, repository: GitHubRepository) -> list[str]:
        pages = self._pages(f"/repos/{repository.name}/branches", repository.installation_id)
        return [item["name"] async for item in pages]

    async def commits(self, repository: GitHubRepository, branch: str) -> list[CommitDTO]:
        params = {"sha": branch, "per_page": 30}
        return [
            CommitDTO(
                sha=item["sha"],
                message=item["commit"]["message"].splitlines()[0] if item["commit"]["message"] else "",
                author=item["commit"]["author"]["name"],
                date=datetime.fromisoformat(item["commit"]["author"]["date"]),
            )
            for item in await self._repository_call(repository, "GET", "/commits", params=params)
        ]

    async def read_public_file(self, repository: str, path: str, branch: str) -> bytes | None:
        return await self._read_file(repository, path, branch, None)

    async def read_file(self, repository: GitHubRepository, path: str, branch: str) -> bytes | None:
        token = await self.installation_token(repository.installation_id)
        return await self._read_file(repository.name, path, branch, token)

    async def _read_file(self, repository: str, path: str, branch: str, token: str | None) -> bytes | None:
        try:
            data = await self.call(
                "GET", f"/repos/{repository}/contents/{path}", token, params={"ref": branch}
            )
        except GitHubNotFound:
            return None
        # A list is a directory; symlinks to elsewhere and files over 1 MB come without content.
        content = data.get("content") if isinstance(data, dict) else None
        return base64.b64decode(content) if content else None

    async def _repository_call(
        self, repository: GitHubRepository, method: str, path: str, **options: Any
    ) -> Any:
        token = await self.installation_token(repository.installation_id)
        return await self.call(method, f"/repos/{repository.name}{path}", token, **options)

    async def create_deployment(
        self, repository: GitHubRepository, *, sha: str, environment: str, production: bool
    ) -> int:
        body = {
            "ref": sha,
            "environment": environment,
            "production_environment": production,
            "auto_merge": False,
            "required_contexts": [],
        }
        created = await self._repository_call(repository, "POST", "/deployments", json=body)
        return int(created["id"])

    async def report_deployment(
        self, repository: GitHubRepository, deployment_id: int, report: DeploymentReport
    ) -> None:
        body = {"state": report.state, "description": report.description}
        if report.environment_url:
            body["environment_url"] = report.environment_url
        if report.log_url:
            body["log_url"] = report.log_url
        await self._repository_call(repository, "POST", f"/deployments/{deployment_id}/statuses", json=body)

    async def create_check(self, repository: GitHubRepository, report: CheckReport) -> int:
        body = {**_check(report), "head_sha": report.sha}
        return int((await self._repository_call(repository, "POST", "/check-runs", json=body))["id"])

    async def update_check(self, repository: GitHubRepository, check_id: int, report: CheckReport) -> None:
        await self._repository_call(repository, "PATCH", f"/check-runs/{check_id}", json=_check(report))


def _check(report: CheckReport) -> dict[str, Any]:
    body: dict[str, Any] = {
        "name": report.name,
        "status": "completed" if report.conclusion else "in_progress",
        "output": {"title": report.title, "summary": report.summary},
    }
    if report.conclusion:
        body["conclusion"] = report.conclusion
    if report.details_url:
        body["details_url"] = report.details_url
    return body


@lru_cache
def get_github() -> GitHubClient:
    """One per process: it keeps the tokens."""
    return GitHubClient(get_config().github_api_url, get_cipher())
