from collections.abc import Iterable, Sequence
from datetime import datetime

from sqlalchemy import delete, exists, insert, select, update
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from autodeploy.deployments.core.domain.entities import Deployment, JobRun, LogLine
from autodeploy.deployments.core.domain.enums import IN_PROGRESS, DeploymentStatus, RunStatus, Trigger
from autodeploy.deployments.core.domain.ids import DeploymentID, JobRunID
from autodeploy.deployments.core.domain.repository import (
    IDeploymentLogRepository,
    IDeploymentRepository,
    IJobRunRepository,
)
from autodeploy.deployments.infrastructure.orm import DeploymentLogORM, DeploymentORM, JobRunORM
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.projects.core.domain.repository import IApplicationRepository
from autodeploy.projects.core.domain.value_objects import AppConfig
from autodeploy.shared.core.domain import clock
from autodeploy.shared.infrastructure.db.repository import BaseSARepository
from autodeploy.shared.infrastructure.jobs import JobORM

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
        self,
        limit: int,
        application_id: ApplicationID | None = None,
        before: DeploymentID | None = None,
        among: Iterable[ApplicationID] | None = None,
    ) -> list[Deployment]:
        query = select(DeploymentORM).order_by(DeploymentORM.id.desc()).limit(limit)
        if application_id:
            query = query.where(DeploymentORM.application_id == application_id.value)
        if before:
            query = query.where(DeploymentORM.id < before.value)
        if among is not None:
            query = query.where(DeploymentORM.application_id.in_({id.value for id in among}))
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


_UNFINISHED = (RunStatus.QUEUED.value, RunStatus.RUNNING.value)


class SAJobRunRepository(BaseSARepository[JobRun, JobRunORM, JobRunID], IJobRunRepository):
    orm_model = JobRunORM

    def map_to_entity(self, model: JobRunORM) -> JobRun:
        return JobRun(
            id=JobRunID(model.id),
            application_id=ApplicationID(model.application_id),
            name=model.name,
            command=model.command,
            timeout_minutes=model.timeout_minutes,
            created_by=model.created_by,
            created_at=model.created_at,
            status=RunStatus(model.status),
            job_id=model.job_id,
            started_at=model.started_at,
            finished_at=model.finished_at,
            exit_code=model.exit_code,
            error=model.error,
            output=model.output,
        )

    def update_model(self, model: JobRunORM, entity: JobRun) -> None:
        model.application_id = entity.application_id.value
        model.name = entity.name
        model.command = entity.command
        model.timeout_minutes = entity.timeout_minutes
        model.created_by = entity.created_by
        model.created_at = entity.created_at
        model.status = entity.status.value
        model.job_id = entity.job_id
        model.started_at = entity.started_at
        model.finished_at = entity.finished_at
        model.exit_code = entity.exit_code
        model.error = entity.error
        model.output = entity.output

    async def list_newest(self, application_id: ApplicationID, name: str, limit: int) -> list[JobRun]:
        return await self._all(
            select(JobRunORM)
            .where(JobRunORM.application_id == application_id.value, JobRunORM.name == name)
            .order_by(JobRunORM.id.desc())
            .limit(limit)
        )

    async def get_newest(self, application_id: ApplicationID) -> dict[str, JobRun]:
        found = await self._all(
            select(JobRunORM)
            .where(JobRunORM.application_id == application_id.value)
            .ext(distinct_on(JobRunORM.name))
            .order_by(JobRunORM.name, JobRunORM.id.desc())
        )
        return {run.name: run for run in found}

    async def is_running(self, application_id: ApplicationID, name: str) -> bool:
        return await self._exists(
            select(JobRunORM.id).where(
                JobRunORM.application_id == application_id.value,
                JobRunORM.name == name,
                JobRunORM.status.in_(_UNFINISHED),
            )
        )

    async def list_lost(self) -> list[JobRun]:
        is_open = exists().where(JobORM.id == JobRunORM.job_id, JobORM.status.in_(("queued", "running")))
        return await self._all(select(JobRunORM).where(JobRunORM.status.in_(_UNFINISHED), ~is_open))

    async def prune(self, application_id: ApplicationID, name: str, keep: int) -> None:
        of_job = (JobRunORM.application_id == application_id.value, JobRunORM.name == name)
        newest = select(JobRunORM.id).where(*of_job).order_by(JobRunORM.id.desc()).limit(keep)
        await self._session.execute(delete(JobRunORM).where(*of_job, JobRunORM.id.not_in(newest)))

    async def fail_unfinished(self, error: str) -> None:
        await self._session.execute(
            update(JobRunORM)
            .where(JobRunORM.status.in_(_UNFINISHED))
            .values(status=RunStatus.FAILED.value, error=error, finished_at=clock.now())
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
