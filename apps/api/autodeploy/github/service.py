import hashlib
import hmac
import secrets
from typing import Any
from urllib.parse import quote

from pydantic import BaseModel
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from autodeploy.core.crypto import decrypt, encrypt
from autodeploy.core.errors import AppError, ConflictError, ForbiddenError, UnauthorizedError
from autodeploy.core.jobs import enqueue
from autodeploy.github import client
from autodeploy.github.models import GitHubApp, GitHubEvent, GitHubInstallation
from autodeploy.identity.models import Setting
from autodeploy.identity.settings import load, load_settings, save
from autodeploy.projects.models import Application


class ManifestState(BaseModel):
    value: str


class Manifest(BaseModel):
    """The browser posts `manifest` to `url`; GitHub then shows a one-click confirmation."""

    url: str
    manifest: dict[str, Any]


async def start_manifest(session: AsyncSession, organization: str | None) -> Manifest:
    settings = await load_settings(session)
    if not settings.platform_domain:
        raise ConflictError("Set the panel domain in Settings first: GitHub has to reach this server")
    base = f"https://{settings.platform_domain}"
    state = secrets.token_urlsafe(24)
    await save(session, "github_state", ManifestState(value=state))
    owner = f"organizations/{quote(organization, safe='')}/" if organization else ""
    return Manifest(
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


async def finish_manifest(session: AsyncSession, code: str, state: str) -> None:
    expected = await load(session, "github_state", ManifestState)
    if expected is None or not hmac.compare_digest(expected.value.encode(), state.encode()):
        raise ForbiddenError("This GitHub setup link is not valid any more. Start again")
    data = await client.call("POST", f"/app-manifests/{quote(code, safe='')}/conversions")
    app = GitHubApp(
        id=data["id"],
        slug=data["slug"],
        name=data["name"],
        html_url=data["html_url"],
        private_key=encrypt(data["pem"]),
        webhook_secret=encrypt(data["webhook_secret"]),
    )
    await save(session, "github_app", app)
    await session.execute(delete(Setting).where(Setting.key == "github_state"))


async def disconnect(session: AsyncSession) -> None:
    """Forget the App. Deleting it on GitHub is up to the owner; applications keep their settings."""
    await session.execute(delete(Setting).where(Setting.key == "github_app"))
    await session.execute(delete(GitHubInstallation))


async def sync_installations(session: AsyncSession) -> None:
    current = {item["id"]: item for item in await client.installations()}
    await session.execute(delete(GitHubInstallation).where(GitHubInstallation.id.not_in(current)))
    for item in current.values():
        await _save_installation(session, item["id"], item["account"]["login"], bool(item["suspended_at"]))


async def _save_installation(session: AsyncSession, key: int, account: str, suspended: bool) -> None:
    values = {"account": account, "suspended": suspended}
    statement = insert(GitHubInstallation).values(id=key, **values)
    await session.execute(statement.on_conflict_do_update(index_elements=["id"], set_=values))


# --- webhooks


async def verify_signature(session: AsyncSession, body: bytes, signature: str) -> None:
    app = await load(session, "github_app", GitHubApp)
    if app is None:
        raise UnauthorizedError("GitHub is not connected")
    digest = hmac.new(decrypt(app.webhook_secret).encode(), body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(f"sha256={digest}".encode(), signature.encode()):
        raise UnauthorizedError("Invalid signature")


async def receive(session: AsyncSession, delivery_id: str, event: str, payload: dict[str, Any]) -> bool:
    """Queue the event once. False when this delivery was already received."""
    repository = (payload.get("repository") or {}).get("full_name")
    statement = insert(GitHubEvent).values(delivery_id=delivery_id, event=event, repository=repository)
    inserted = await session.scalar(statement.on_conflict_do_nothing().returning(GitHubEvent.delivery_id))
    if inserted is None:
        return False
    if (wanted := _extract(event, payload)) is not None:
        job = {"delivery_id": delivery_id, "event": event, **wanted}
        await enqueue(session, "github.event", job, key=f"github:{repository}", max_attempts=3)
    return True


def _extract(event: str, payload: dict[str, Any]) -> dict[str, Any] | None:
    """The few fields the job needs; whole payloads reach megabytes. None: nothing to do."""
    match event:
        case "push" if payload["ref"].startswith("refs/heads/") and not payload["deleted"]:
            commit = payload["head_commit"] or {}
            return {
                "repository": payload["repository"]["full_name"],
                "branch": payload["ref"].removeprefix("refs/heads/"),
                "commit": payload["after"],
                "message": commit.get("message", "")[:500],
                "author": payload["sender"]["login"],
                "files": _changed_files(payload),
            }
        case "pull_request" if payload["action"] in ("opened", "reopened", "synchronize", "closed"):
            pull = payload["pull_request"]
            repository = payload["repository"]["full_name"]
            # A fork's code would run with this project's variables. Its repository is null once deleted.
            if (pull["head"]["repo"] or {}).get("full_name") != repository:
                return None
            return {
                "action": payload["action"],
                "repository": repository,
                "number": payload["number"],
                "base": pull["base"]["ref"],
                "branch": pull["head"]["ref"],
                "commit": pull["head"]["sha"],
                "title": pull["title"][:500],
                "author": payload["sender"]["login"],
            }
        case "installation":
            installation = payload["installation"]
            return {
                "action": payload["action"],
                "installation_id": installation["id"],
                "account": installation["account"]["login"],
            }
        case "repository" if payload["action"] == "renamed":
            owner = payload["repository"]["owner"]["login"]
            return {
                "old": f"{owner}/{payload['changes']['repository']['name']['from']}",
                "new": payload["repository"]["full_name"],
            }
    return None


def _changed_files(payload: dict[str, Any]) -> list[str] | None:
    """None when GitHub does not say: new or force-pushed branches, and very large pushes."""
    commits = payload.get("commits") or []
    if payload.get("created") or payload.get("forced") or not 0 < len(commits) < 1000:
        return None
    files = {name for commit in commits for kind in ("added", "removed", "modified") for name in commit[kind]}
    return sorted(files) if len(files) <= 3000 else None


async def apply_installation(session: AsyncSession, action: str, key: int, account: str) -> str:
    if action == "deleted":
        await session.execute(delete(GitHubInstallation).where(GitHubInstallation.id == key))
    else:
        await _save_installation(session, key, account, action == "suspend")
    return f"installation {action}"


async def apply_rename(session: AsyncSession, old: str, new: str) -> str:
    await session.execute(update(Application).where(Application.repository == old).values(repository=new))
    return f"renamed {old}"[:200]


async def require_installation(session: AsyncSession, installation_id: int) -> None:
    installation = await session.scalar(
        select(GitHubInstallation).where(GitHubInstallation.id == installation_id)
    )
    if installation is None:
        raise AppError("This GitHub installation is not connected")
    if installation.suspended:
        raise AppError("This GitHub installation is suspended")
