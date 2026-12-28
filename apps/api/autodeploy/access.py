"""Who may see and change what.

Every endpoint for signed-in users asks here, with the ids in its path. So none can forget the check:
with an unknown kind of id in a path, the API does not even start (check_routes).
"""

import re
from collections.abc import Sequence
from uuid import UUID

from fastapi import Request
from fastapi.routing import iter_route_contexts
from sqlalchemy import Select, select
from sqlalchemy.orm import InstrumentedAttribute
from starlette.routing import BaseRoute

from autodeploy.deployments.infrastructure.orm import DeploymentORM, JobRunORM
from autodeploy.identity.core.application.exceptions import EditorRequired
from autodeploy.identity.core.application.queries import UserResultDTO
from autodeploy.identity.core.domain.access import Access, Level
from autodeploy.identity.core.domain.enums import Role
from autodeploy.networking.infrastructure.orm import DomainORM
from autodeploy.observability.infrastructure.orm import DashboardORM, IssueORM
from autodeploy.projects.infrastructure.orm import (
    ApplicationORM,
    EnvironmentORM,
    ProjectMemberORM,
    ProjectORM,
)
from autodeploy.resources.infrastructure.orm import ResourceLinkORM, ResourceORM
from autodeploy.shared.core.application.exceptions import NotFound
from autodeploy.shared.infrastructure.db.session import session_scope
from autodeploy.shared.presentation.http.app import UNSAFE

_of_environment = select(EnvironmentORM.project_id)
_of_application = _of_environment.join(ApplicationORM, ApplicationORM.environment_id == EnvironmentORM.id)
# How to find the project of each id.
_PROJECT: dict[str, tuple[Select[UUID], InstrumentedAttribute[UUID]]] = {
    "project_id": (select(ProjectORM.id), ProjectORM.id),
    "environment_id": (_of_environment, EnvironmentORM.id),
    "application_id": (_of_application, ApplicationORM.id),
    "deployment_id": (
        _of_application.join(DeploymentORM, DeploymentORM.application_id == ApplicationORM.id),
        DeploymentORM.id,
    ),
    "run_id": (_of_application.join(JobRunORM, JobRunORM.application_id == ApplicationORM.id), JobRunORM.id),
    "domain_id": (
        _of_application.join(DomainORM, DomainORM.application_id == ApplicationORM.id),
        DomainORM.id,
    ),
    "issue_id": (_of_application.join(IssueORM, IssueORM.application_id == ApplicationORM.id), IssueORM.id),
    "link_id": (
        _of_application.join(ResourceLinkORM, ResourceLinkORM.application_id == ApplicationORM.id),
        ResourceLinkORM.id,
    ),
    "resource_id": (
        _of_environment.join(ResourceORM, ResourceORM.environment_id == EnvironmentORM.id),
        ResourceORM.id,
    ),
}
# These lead to nothing of a project, or their endpoint checks by itself.
_OPEN = {"trace_id", "user_id", "token_id", "channel_id", "rule_id"}


def check_routes(routes: Sequence[BaseRoute]) -> None:
    for route in iter_route_contexts(routes):
        for name in re.findall(r"\{(\w+_id)", route.path or ""):
            if name not in _OPEN and name not in _PROJECT and name != "dashboard_id":
                raise RuntimeError(f"{name} is not known in access.py")


async def authorize(request: Request, user: UserResultDTO) -> Access:
    if user.role == Role.ADMIN:
        return Access(levels=None)
    async with session_scope() as session:
        rows = await session.execute(
            select(ProjectMemberORM.project_id, ProjectMemberORM.level).where(
                ProjectMemberORM.user_id == user.id
            )
        )
        levels = {project_id: Level(level) for project_id, level in rows}
        names = {name: id for name, id in await session.execute(select(ProjectORM.name, ProjectORM.id))}
        access = Access(levels=levels, names=names)
        for name, value in request.path_params.items():
            if name == "dashboard_id":
                title = await session.scalar(select(DashboardORM.name).where(DashboardORM.id == _uuid(value)))
                if title is None or not access.sees_named(title):
                    raise NotFound("Not found")
            elif name in _PROJECT:
                query, column = _PROJECT[name]
                project_id = await session.scalar(query.where(column == _uuid(value)))
                # As if it did not exist: whoever guesses an id learns nothing.
                if project_id is None or not access.sees(project_id):
                    raise NotFound("Not found")
                if request.method in UNSAFE and levels[project_id] is not Level.EDITOR:
                    raise EditorRequired("You can only look at this project. Ask an administrator for more")
    return access


def _uuid(value: str) -> UUID:
    try:
        return UUID(value)
    except ValueError:
        raise NotFound("Not found") from None
