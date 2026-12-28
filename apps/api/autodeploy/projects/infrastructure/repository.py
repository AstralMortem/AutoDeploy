from collections.abc import Iterable
from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from autodeploy.identity.core.domain.access import Level
from autodeploy.projects.core.domain.entities import Application, Environment, Project, Variable
from autodeploy.projects.core.domain.enums import RuntimeStatus, Source
from autodeploy.projects.core.domain.ids import ApplicationID, EnvironmentID, ProjectID, VariableID
from autodeploy.projects.core.domain.repository import (
    IApplicationRepository,
    IEnvironmentRepository,
    IProjectMemberRepository,
    IProjectRepository,
    IVariableRepository,
)
from autodeploy.projects.core.domain.value_objects import AppConfig
from autodeploy.projects.infrastructure.orm import (
    ApplicationORM,
    EnvironmentORM,
    ProjectMemberORM,
    ProjectORM,
    VariableORM,
)
from autodeploy.shared.infrastructure.db.repository import BaseSARepository


def _project(model: ProjectORM) -> Project:
    return Project(
        id=ProjectID(model.id),
        name=model.name,
        description=model.description,
        created_at=model.created_at,
    )


def _environment(model: EnvironmentORM) -> Environment:
    return Environment(
        id=EnvironmentID(model.id),
        project=_project(model.project),
        name=model.name,
        created_at=model.created_at,
        previews_enabled=model.previews_enabled,
        preview_of=EnvironmentID(model.preview_of) if model.preview_of else None,
        preview_repository=model.preview_repository,
        preview_number=model.preview_number,
        expires_at=model.expires_at,
    )


class SAProjectRepository(BaseSARepository[Project, ProjectORM, ProjectID], IProjectRepository):
    orm_model = ProjectORM

    def map_to_entity(self, model: ProjectORM) -> Project:
        return _project(model)

    def update_model(self, model: ProjectORM, entity: Project) -> None:
        model.name = entity.name
        model.description = entity.description
        model.created_at = entity.created_at

    async def list_all(self) -> list[Project]:
        return await self._all(select(ProjectORM).order_by(ProjectORM.name))

    async def is_name_taken(self, name: str) -> bool:
        return await self._exists(select(ProjectORM.id).where(ProjectORM.name == name))


class SAEnvironmentRepository(
    BaseSARepository[Environment, EnvironmentORM, EnvironmentID], IEnvironmentRepository
):
    orm_model = EnvironmentORM

    def map_to_entity(self, model: EnvironmentORM) -> Environment:
        return _environment(model)

    def update_model(self, model: EnvironmentORM, entity: Environment) -> None:
        model.project_id = entity.project.id.value
        model.name = entity.name
        model.created_at = entity.created_at
        model.previews_enabled = entity.previews_enabled
        model.preview_of = entity.preview_of.value if entity.preview_of else None
        model.preview_repository = entity.preview_repository
        model.preview_number = entity.preview_number
        model.expires_at = entity.expires_at

    async def list_all(self) -> list[Environment]:
        return await self._all(select(EnvironmentORM))

    async def list_by_ids(self, ids: Iterable[EnvironmentID]) -> list[Environment]:
        return await self._all(select(EnvironmentORM).where(EnvironmentORM.id.in_({id.value for id in ids})))

    async def list_in(self, project_ids: Iterable[ProjectID]) -> list[Environment]:
        keys = [id.value for id in project_ids]
        query = select(EnvironmentORM).where(EnvironmentORM.project_id.in_(keys))
        return await self._all(query.order_by(EnvironmentORM.created_at))

    async def is_name_taken(self, project_id: ProjectID, name: str) -> bool:
        return await self._exists(
            select(EnvironmentORM.id).where(
                EnvironmentORM.project_id == project_id.value, EnvironmentORM.name == name
            )
        )

    async def has_previews(self, id: EnvironmentID) -> bool:
        return await self._exists(select(EnvironmentORM.id).where(EnvironmentORM.preview_of == id.value))

    async def get_other_template(self, environment: Environment) -> Environment | None:
        return await self._first(
            select(EnvironmentORM).where(
                EnvironmentORM.project_id == environment.project.id.value,
                EnvironmentORM.previews_enabled,
                EnvironmentORM.id != environment.id.value,
            )
        )

    async def list_templates(self, repository: str, branch: str) -> list[Environment]:
        sources = select(ApplicationORM.environment_id).where(
            ApplicationORM.source == Source.GITHUB.value,
            ApplicationORM.repository == repository,
            ApplicationORM.branch == branch,
            ~ApplicationORM.deleting,
        )
        return await self._all(
            select(EnvironmentORM).where(EnvironmentORM.previews_enabled, EnvironmentORM.id.in_(sources))
        )

    async def list_previews(self, repository: str, number: int) -> list[Environment]:
        return await self._all(
            select(EnvironmentORM).where(
                EnvironmentORM.preview_repository == repository, EnvironmentORM.preview_number == number
            )
        )

    async def list_expired_previews(self, now: datetime) -> list[Environment]:
        return await self._all(
            select(EnvironmentORM).where(
                EnvironmentORM.preview_repository.is_not(None), EnvironmentORM.expires_at <= now
            )
        )


class SAApplicationRepository(
    BaseSARepository[Application, ApplicationORM, ApplicationID], IApplicationRepository
):
    orm_model = ApplicationORM

    def map_to_entity(self, model: ApplicationORM) -> Application:
        return Application(
            id=ApplicationID(model.id),
            environment=_environment(model.environment),
            name=model.name,
            config=AppConfig.from_dict({name: getattr(model, name) for name in AppConfig.field_names()}),
            created_at=model.created_at,
            stopped=model.stopped,
            deleting=model.deleting,
            runtime_status=RuntimeStatus(model.runtime_status),
        )

    def update_model(self, model: ApplicationORM, entity: Application) -> None:
        model.environment_id = entity.environment.id.value
        model.name = entity.name
        model.created_at = entity.created_at
        model.stopped = entity.stopped
        model.deleting = entity.deleting
        model.runtime_status = entity.runtime_status.value
        for name, value in entity.config.to_dict().items():
            setattr(model, name, value)

    async def list_all(self) -> list[Application]:
        return await self._all(select(ApplicationORM))

    async def list_by_ids(self, ids: Iterable[ApplicationID]) -> list[Application]:
        return await self._all(select(ApplicationORM).where(ApplicationORM.id.in_({id.value for id in ids})))

    async def list_in(self, environment_ids: Iterable[EnvironmentID]) -> list[Application]:
        keys = [id.value for id in environment_ids]
        query = select(ApplicationORM).where(ApplicationORM.environment_id.in_(keys))
        return await self._all(query.order_by(ApplicationORM.name))

    async def is_name_taken(self, environment_id: EnvironmentID, name: str) -> bool:
        return await self._exists(
            select(ApplicationORM.id).where(
                ApplicationORM.environment_id == environment_id.value, ApplicationORM.name == name
            )
        )

    async def list_auto_deployed(self, repository: str, branch: str) -> list[Application]:
        return await self._all(
            select(ApplicationORM).where(
                ApplicationORM.source == Source.GITHUB.value,
                ApplicationORM.repository == repository,
                ApplicationORM.branch == branch,
                ApplicationORM.auto_deploy,
                ~ApplicationORM.deleting,
            )
        )

    async def list_with_status(self, status: RuntimeStatus) -> list[Application]:
        return await self._all(select(ApplicationORM).where(ApplicationORM.runtime_status == status.value))

    async def rename_repository(self, old: str, new: str) -> None:
        await self._session.execute(
            update(ApplicationORM).where(ApplicationORM.repository == old).values(repository=new)
        )


class SAVariableRepository(BaseSARepository[Variable, VariableORM, VariableID], IVariableRepository):
    orm_model = VariableORM

    def map_to_entity(self, model: VariableORM) -> Variable:
        return Variable(
            id=VariableID(model.id),
            application_id=ApplicationID(model.application_id),
            name=model.name,
            value=model.value,
            is_secret=model.is_secret,
            is_build=model.is_build,
        )

    def update_model(self, model: VariableORM, entity: Variable) -> None:
        model.application_id = entity.application_id.value
        model.name = entity.name
        model.value = entity.value
        model.is_secret = entity.is_secret
        model.is_build = entity.is_build

    async def list_for(self, application_id: ApplicationID) -> list[Variable]:
        query = select(VariableORM).where(VariableORM.application_id == application_id.value)
        return await self._all(query.order_by(VariableORM.name))


class SAProjectMemberRepository(IProjectMemberRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_for(self, project_id: ProjectID) -> dict[UUID, Level]:
        found = await self._session.execute(
            select(ProjectMemberORM.user_id, ProjectMemberORM.level).where(
                ProjectMemberORM.project_id == project_id.value
            )
        )
        return {user_id: Level(level) for user_id, level in found}

    async def put(self, project_id: ProjectID, user_id: UUID, level: Level) -> None:
        await self._session.merge(
            ProjectMemberORM(project_id=project_id.value, user_id=user_id, level=level.value)
        )

    async def remove(self, project_id: ProjectID, user_id: UUID) -> None:
        await self._session.execute(
            delete(ProjectMemberORM).where(
                ProjectMemberORM.project_id == project_id.value, ProjectMemberORM.user_id == user_id
            )
        )
