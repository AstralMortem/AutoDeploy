"""Worker only."""

from datetime import timedelta
from pathlib import PurePosixPath
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from autodeploy.core.db import session_scope, utcnow
from autodeploy.core.jobs import JobContext, job, periodic
from autodeploy.deployments.models import Deployment
from autodeploy.deployments.service import CommitInfo, create_deployment
from autodeploy.github import client, previews, service
from autodeploy.github.models import GitHubEvent
from autodeploy.identity.settings import load_settings
from autodeploy.networking.models import Domain
from autodeploy.projects.models import Application

log = structlog.get_logger("autodeploy.github")


@job("github.event")
async def handle_event(ctx: JobContext) -> None:
    data = ctx.payload
    async with session_scope() as session:
        match data["event"]:
            case "push":
                result = await _push(session, data)
            case "pull_request" if data["action"] == "closed":
                result = await previews.close(session, data)
            case "pull_request":
                result = await previews.update(session, data)
            case "installation":
                result = await service.apply_installation(
                    session, data["action"], data["installation_id"], data["account"]
                )
            case "repository":
                result = await service.apply_rename(session, data["old"], data["new"])
            case _:
                result = "ignored"
        # Same transaction as the effects, so a retry never applies them twice.
        await session.execute(
            update(GitHubEvent).where(GitHubEvent.delivery_id == data["delivery_id"]).values(result=result)
        )


def _is_watched(patterns: list[str], files: list[str] | None) -> bool:
    if not patterns or files is None:
        return True
    return any(PurePosixPath(name).full_match(pattern) for name in files for pattern in patterns)


async def _push(session: AsyncSession, data: dict[str, Any]) -> str:
    applications = (
        await session.scalars(
            select(Application).where(
                Application.source == "github",
                Application.repository == data["repository"],
                Application.branch == data["branch"],
                Application.auto_deploy,
                ~Application.deleting,
            )
        )
    ).all()
    commit = CommitInfo(sha=data["commit"], message=data["message"], ref=data["branch"])
    affected = [item for item in applications if _is_watched(item.watch_paths, data["files"])]
    for application in affected:
        await create_deployment(
            session, application, trigger="push", created_by=data["author"], commit=commit
        )
    return f"{len(affected)} deployments, {len(applications) - len(affected)} not affected"


_STATES = {"active": "success", "failed": "failure", "cancelled": "inactive"}


@job("github.report")
async def report(ctx: JobContext) -> None:
    """Show the deployment's current state on GitHub. A job of its own: GitHub being down must not matter."""
    async with session_scope() as session:
        deployment = await session.get(Deployment, UUID(ctx.payload["deployment_id"]))
        settings = await load_settings(session)
    if deployment is None or not deployment.commit_sha:
        return
    config, environment = deployment.config, deployment.application.environment
    token = await client.installation_token(config["installation_id"])
    path = f"/repos/{config['repository']}/deployments"
    if deployment.github_id is None:
        body = {
            "ref": deployment.commit_sha,
            "environment": f"{environment.project.name} / {environment.name} / {deployment.application.name}",
            "production_environment": environment.name == "production",
            "auto_merge": False,
            "required_contexts": [],
        }
        github_id = (await client.call("POST", path, token, json=body))["id"]
        async with session_scope() as session:
            await session.execute(
                update(Deployment).where(Deployment.id == deployment.id).values(github_id=github_id)
            )
    else:
        github_id = deployment.github_id
    status = {
        "state": _STATES.get(deployment.status, "in_progress"),
        "description": (deployment.error or "")[:140],
    }
    async with session_scope() as session:
        domain = await session.scalar(
            select(Domain).where(Domain.application_id == deployment.application_id, Domain.verified).limit(1)
        )
    if domain and deployment.status == "active":
        status["environment_url"] = f"{'https' if domain.https else 'http'}://{domain.hostname}"
    details = None
    if settings.platform_domain:
        details = status["log_url"] = f"https://{settings.platform_domain}/deployments/{deployment.id}"
    await client.call("POST", f"{path}/{github_id}/statuses", token, json=status)
    await _report_check(deployment, token, details)


_CONCLUSIONS = {"active": "success", "failed": "failure", "cancelled": "cancelled"}


async def _report_check(deployment: Deployment, token: str, details: str | None) -> None:
    """A check on the commit, so that branch protection can require a deployment to succeed."""
    application = deployment.application
    conclusion = _CONCLUSIONS.get(deployment.status)
    # No build log here: checks of a public repository are public.
    body: dict[str, Any] = {
        "name": f"{application.environment.project.name} / {application.name}",
        "status": "completed" if conclusion else "in_progress",
        "output": {"title": deployment.status.replace("_", " "), "summary": deployment.error or "No errors"},
    }
    if conclusion:
        body["conclusion"] = conclusion
    if details:
        body["details_url"] = details
    path = f"/repos/{deployment.config['repository']}/check-runs"
    if deployment.github_check_id:
        await client.call("PATCH", f"{path}/{deployment.github_check_id}", token, json=body)
        return
    created = await client.call("POST", path, token, json={**body, "head_sha": deployment.commit_sha})
    async with session_scope() as session:
        await session.execute(
            update(Deployment).where(Deployment.id == deployment.id).values(github_check_id=created["id"])
        )


@periodic(24 * 3600)
async def purge_events() -> None:
    async with session_scope() as session:
        await session.execute(
            delete(GitHubEvent).where(GitHubEvent.created_at < utcnow() - timedelta(days=30))
        )
