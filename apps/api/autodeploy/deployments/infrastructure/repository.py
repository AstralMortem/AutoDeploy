from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import delete, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from autodeploy.deployments.core.domain.entities import Deployment, LogLine
from autodeploy.deployments.core.domain.enums import IN_PROGRESS, DeploymentStatus, Trigger
from autodeploy.deployments.core.domain.ids import DeploymentID
from autodeploy.deployments.core.domain.repository import IDeploymentLogRepository, IDeploymentRepository
from autodeploy.deployments.infrastructure.orm import DeploymentLogORM, DeploymentORM
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.projects.core.domain.repository import IApplicationRepository
from autodeploy.projects.core.domain.value_objects import AppConfig
from autodeploy.shared.core.domain import clock
from autodeploy.shared.infrastructure.db.repository import BaseSARepository

_WERE_LIVE = (DeploymentStatus.ACTIVE, DeploymentStatus.SUPERSEDED, DeploymentStatus.ROLLED_BACK)


class SADeploymentRepository(
    BaseSARepository[Deployment, DeploymentORM, DeploymentID], IDeploymentRepository
):
    orm_model = DeploymentORM

    def __init__(self, session: AsyncSession, applications: IApplicationRepository) -> None:
        super().__init__(session)
        self._applications = applications

    async def _map(self, models: Sequence[DeploymentORM]) -> list[Deployment]:
        ids = {ApplicationID(model.application_id) for model in models}
        applications = {item.id.value: item for item in await self._applications.list_by_ids(ids)}
        return [
            Deployment(
                id=DeploymentID(model.id),
                application=applications[model.application_id],
                trigger=Trigger(model.trigger),
                created_by=model.created_by,
                config=AppConfig.from_dict(model.config),
                variables=model.variables,
                created_at=model.created_at,
                status=DeploymentStatus(model.status),
                image=model.image,
                ref=model.ref,
                commit_sha=model.commit_sha,
                commit_message=model.commit_message,
                rollback_of=DeploymentID(model.rollback_of) if model.rollback_of else None,
                job_id=model.job_id,
                github_id=model.github_id,
                github_check_id=model.github_check_id,
                error=model.error,
                started_at=model.started_at,
                finished_at=model.finished_at,
            )
            for model in models
        ]

    def update_model(self, model: DeploymentORM, entity: Deployment) -> None:
        model.application_id = entity.application.id.value
        model.trigger = entity.trigger.value
        model.created_by = entity.created_by
        model.config = entity.config.to_dict()
        model.variables = entity.variables
        model.created_at = entity.created_at
        model.status = entity.status.value
        model.image = entity.image
        model.ref = entity.ref
        model.commit_sha = entity.commit_sha
        model.commit_message = entity.commit_message
        model.rollback_of = entity.rollback_of.value if entity.rollback_of else None
        model.job_id = entity.job_id
        model.github_id = entity.github_id
        model.github_check_id = entity.github_check_id
        model.error = entity.error
        model.started_at = entity.started_at
        model.finished_at = entity.finished_at

    async def get_active(self, application_id: ApplicationID) -> Deployment | None:
        return await self._first(
            select(DeploymentORM).where(
                DeploymentORM.application_id == application_id.value,
                DeploymentORM.status == DeploymentStatus.ACTIVE.value,
            )
        )

    async def list_newest(
        self, limit: int, application_id: ApplicationID | None = None, before: DeploymentID | None = None
    ) -> list[Deployment]:
        query = select(DeploymentORM).order_by(DeploymentORM.id.desc()).limit(limit)
        if application_id:
            query = query.where(DeploymentORM.application_id == application_id.value)
        if before:
            query = query.where(DeploymentORM.id < before.value)
        return await self._all(query)

    async def list_queued(self, application_id: ApplicationID) -> list[Deployment]:
        return await self._all(
            select(DeploymentORM).where(
                DeploymentORM.application_id == application_id.value,
                DeploymentORM.status == DeploymentStatus.QUEUED.value,
            )
        )

    async def list_with_image(self, application_id: ApplicationID) -> list[Deployment]:
        return await self._all(
            select(DeploymentORM)
            .where(
                DeploymentORM.application_id == application_id.value,
                DeploymentORM.status.in_([status.value for status in _WERE_LIVE]),
                DeploymentORM.image.is_not(None),
            )
            .order_by(DeploymentORM.id.desc())
        )

    async def fail_unfinished(self, error: str) -> None:
        await self._session.execute(
            update(DeploymentORM)
            .where(DeploymentORM.status.in_([status.value for status in IN_PROGRESS]))
            .values(status=DeploymentStatus.FAILED.value, error=error, finished_at=clock.now())
        )


class SADeploymentLogRepository(IDeploymentLogRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, lines: list[LogLine]) -> None:
        rows = [
            {
                "deployment_id": line.deployment_id.value,
                "created_at": line.created_at,
                "stage": line.stage.value,
                "line": line.line,
            }
            for line in lines
        ]
        await self._session.execute(insert(DeploymentLogORM), rows)

    async def list_after(self, deployment_id: DeploymentID, position: int, limit: int) -> list[LogLine]:
        rows = await self._session.scalars(
            select(DeploymentLogORM)
            .where(DeploymentLogORM.deployment_id == deployment_id.value, DeploymentLogORM.id > position)
            .order_by(DeploymentLogORM.id)
            .limit(limit)
        )
        return [
            LogLine(
                deployment_id=DeploymentID(row.deployment_id),
                created_at=row.created_at,
                stage=DeploymentStatus(row.stage),
                line=row.line,
                position=row.id,
            )
            for row in rows
        ]

    async def purge(self, before: datetime) -> None:
        await self._session.execute(delete(DeploymentLogORM).where(DeploymentLogORM.created_at < before))
