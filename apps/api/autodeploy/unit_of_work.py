"""The one unit of work: a transaction over the tables of every module.

Modules do not see this class in their core. Each declares the repositories it needs as a protocol in
core/application/ports.py, and this satisfies all of them (docs/adr.md, decision 3).
"""

from autodeploy.deployments.infrastructure.repository import (
    SADeploymentLogRepository,
    SADeploymentRepository,
    SAJobRunRepository,
)
from autodeploy.github.infrastructure.repository import SAInstallationRepository, SAWebhookEventRepository
from autodeploy.identity.infrastructure.repository import (
    SAApiTokenRepository,
    SAFailedLoginRepository,
    SASessionRepository,
    SAUserRepository,
)
from autodeploy.networking.infrastructure.repository import SADomainRepository
from autodeploy.observability.infrastructure.repository import (
    SAAlertRuleRepository,
    SADashboardRepository,
    SAIssueRepository,
)
from autodeploy.operations.infrastructure.repository import SAAuditRepository, SAEventRepository
from autodeploy.projects.infrastructure.repository import (
    SAApplicationRepository,
    SAEnvironmentRepository,
    SAProjectMemberRepository,
    SAProjectRepository,
    SAVariableRepository,
)
from autodeploy.resources.infrastructure.repository import SAResourceLinkRepository, SAResourceRepository
from autodeploy.shared.infrastructure.db.uow import BaseSAUnitOfWork


class SAUnitOfWork(BaseSAUnitOfWork):
    @property
    def users(self) -> SAUserRepository:
        return SAUserRepository(self.session)

    @property
    def sessions(self) -> SASessionRepository:
        return SASessionRepository(self.session)

    @property
    def api_tokens(self) -> SAApiTokenRepository:
        return SAApiTokenRepository(self.session)

    @property
    def failed_logins(self) -> SAFailedLoginRepository:
        return SAFailedLoginRepository(self.session)

    @property
    def projects(self) -> SAProjectRepository:
        return SAProjectRepository(self.session)

    @property
    def project_members(self) -> SAProjectMemberRepository:
        return SAProjectMemberRepository(self.session)

    @property
    def environments(self) -> SAEnvironmentRepository:
        return SAEnvironmentRepository(self.session)

    @property
    def applications(self) -> SAApplicationRepository:
        return SAApplicationRepository(self.session)

    @property
    def variables(self) -> SAVariableRepository:
        return SAVariableRepository(self.session)

    @property
    def deployments(self) -> SADeploymentRepository:
        return SADeploymentRepository(self.session, self.applications)

    @property
    def deployment_logs(self) -> SADeploymentLogRepository:
        return SADeploymentLogRepository(self.session)

    @property
    def job_runs(self) -> SAJobRunRepository:
        return SAJobRunRepository(self.session)

    @property
    def resources(self) -> SAResourceRepository:
        return SAResourceRepository(self.session, self.environments, self.resource_links)

    @property
    def resource_links(self) -> SAResourceLinkRepository:
        return SAResourceLinkRepository(self.session, self.applications)

    @property
    def domains(self) -> SADomainRepository:
        return SADomainRepository(self.session)

    @property
    def installations(self) -> SAInstallationRepository:
        return SAInstallationRepository(self.session)

    @property
    def webhook_events(self) -> SAWebhookEventRepository:
        return SAWebhookEventRepository(self.session)

    @property
    def dashboards(self) -> SADashboardRepository:
        return SADashboardRepository(self.session)

    @property
    def alert_rules(self) -> SAAlertRuleRepository:
        return SAAlertRuleRepository(self.session)

    @property
    def issues(self) -> SAIssueRepository:
        return SAIssueRepository(self.session)

    @property
    def events(self) -> SAEventRepository:
        return SAEventRepository(self.session)

    @property
    def audit(self) -> SAAuditRepository:
        return SAAuditRepository(self.session)
