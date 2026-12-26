from autodeploy.deployments.core.domain.entities import Deployment
from autodeploy.deployments.core.domain.enums import DeploymentStatus
from autodeploy.deployments.core.domain.ids import DeploymentID
from autodeploy.github.core.application.commands import ReportDeploymentCommand
from autodeploy.github.core.application.ports import (
    CheckReport,
    DeploymentReport,
    GitHubRepository,
    IGitHubClient,
    IGitHubUnitOfWork,
)
from autodeploy.identity.core.domain.settings import PlatformSettings
from autodeploy.shared.core.application.handlers import CommandHandler

_STATES = {
    DeploymentStatus.ACTIVE: "success",
    DeploymentStatus.FAILED: "failure",
    DeploymentStatus.CANCELLED: "inactive",
}
_CONCLUSIONS = {
    DeploymentStatus.ACTIVE: "success",
    DeploymentStatus.FAILED: "failure",
    DeploymentStatus.CANCELLED: "cancelled",
}


class ReportDeploymentCommandHandler(CommandHandler[ReportDeploymentCommand, None]):
    """Show the deployment's current state on GitHub. A job of its own: GitHub being down must not matter."""

    def __init__(self, uow: IGitHubUnitOfWork, github: IGitHubClient) -> None:
        self._uow = uow
        self._github = github

    async def handle(self, cmd: ReportDeploymentCommand) -> None:
        async with self._uow:
            deployment = await self._uow.deployments.get(cmd.deployment_id)
            if deployment is None or not deployment.commit_sha:
                return
            settings = await self._uow.settings.get(PlatformSettings) or PlatformSettings()
            domains = await self._uow.domains.list_for(deployment.application.id)
        config = deployment.config
        assert config.installation_id and config.repository  # guaranteed by AppConfig
        repository = GitHubRepository(installation_id=config.installation_id, name=config.repository)
        details = None
        if settings.platform_domain:
            details = f"https://{settings.platform_domain}/deployments/{deployment.id}"
        verified = next((domain for domain in domains if domain.verified), None)

        github_id = deployment.github_id or await self._create(repository, deployment, deployment.commit_sha)
        await self._github.report_deployment(
            repository,
            github_id,
            DeploymentReport(
                state=_STATES.get(deployment.status, "in_progress"),
                description=(deployment.error or "")[:140],
                environment_url=verified.url if verified and deployment.is_active else None,
                log_url=details,
            ),
        )
        await self._report_check(repository, deployment, deployment.commit_sha, details)

    async def _create(self, repository: GitHubRepository, deployment: Deployment, sha: str) -> int:
        environment = deployment.application.environment
        github_id = await self._github.create_deployment(
            repository,
            sha=sha,
            environment=f"{environment.place} / {deployment.application.name}",
            production=environment.is_production,
        )
        await self._remember(deployment.id, deployment_id=github_id)
        return github_id

    async def _report_check(
        self, repository: GitHubRepository, deployment: Deployment, sha: str, details: str | None
    ) -> None:
        """A check on the commit, so that branch protection can require a deployment to succeed."""
        application = deployment.application
        # No build log here: checks of a public repository are public.
        report = CheckReport(
            name=f"{application.environment.project.name} / {application.name}",
            sha=sha,
            conclusion=_CONCLUSIONS.get(deployment.status),
            title=deployment.status.replace("_", " "),
            summary=deployment.error or "No errors",
            details_url=details,
        )
        if deployment.github_check_id:
            await self._github.update_check(repository, deployment.github_check_id, report)
        else:
            check_id = await self._github.create_check(repository, report)
            await self._remember(deployment.id, check_id=check_id)

    async def _remember(
        self, id: DeploymentID, *, deployment_id: int | None = None, check_id: int | None = None
    ) -> None:
        async with self._uow:
            if current := await self._uow.deployments.get(id):
                current.record_github(deployment=deployment_id, check=check_id)
                await self._uow.deployments.update(current)
                await self._uow.commit()
