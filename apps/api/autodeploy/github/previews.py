"""One temporary environment per pull request: a copy of the project's template environment.

It gets the template's applications and variables, but its own empty databases and queues. Only for
branches of the same repository: a fork could read the variables.
"""

import re
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from autodeploy.core.db import session_scope, utcnow
from autodeploy.core.errors import ConflictError
from autodeploy.core.jobs import periodic
from autodeploy.deployments.service import CommitInfo, create_deployment
from autodeploy.projects.models import Application, Environment, Variable
from autodeploy.projects.schemas import AppConfig, AppCreate
from autodeploy.projects.service import (
    create_application,
    create_environment,
    delete_application,
    delete_environment,
)
from autodeploy.resources.models import Resource
from autodeploy.resources.service import create_resource, delete_resource, link

LIFETIME = timedelta(days=7)  # since the last push


async def close(session: AsyncSession, data: dict[str, Any]) -> str:
    environments = await _existing(session, data)
    for environment in environments:
        environment.expires_at = utcnow()  # the sweep below does the rest
    return f"{len(environments)} previews closed"


async def update(session: AsyncSession, data: dict[str, Any]) -> str:
    """Create or refresh the preview of an open pull request."""
    commit = CommitInfo(ref=data["branch"], sha=data["commit"], message=data["title"])
    environments = await _existing(session, data)
    if not environments:
        templates = await session.scalars(
            select(Environment)
            .join(Environment.applications)
            .where(
                Environment.previews_enabled,
                Application.source == "github",
                Application.repository == data["repository"],
                Application.branch == data["base"],
                ~Application.deleting,
            )
            .distinct()
        )
        environments = [await _copy(session, template, data) for template in templates.all()]
        only_repository = False
    else:
        only_repository = True  # the other applications did not change
    for environment in environments:
        if environment.expires_at and environment.expires_at <= utcnow():
            raise ConflictError("The previous preview is still being deleted")  # the job is retried
        environment.expires_at = utcnow() + LIFETIME
        applications = await session.scalars(
            select(Application).where(Application.environment_id == environment.id)
        )
        for application in applications.all():
            changed = application.repository == data["repository"]
            if changed:
                application.branch = data["branch"]
            if changed or not only_repository:
                await create_deployment(
                    session,
                    application,
                    trigger="pull_request",
                    created_by=data["author"],
                    commit=commit if changed else None,
                )
    return f"{len(environments)} previews"


async def _existing(session: AsyncSession, data: dict[str, Any]) -> list[Environment]:
    query = select(Environment).where(
        Environment.preview_repository == data["repository"], Environment.preview_number == data["number"]
    )
    return list((await session.scalars(query)).all())


async def _copy(session: AsyncSession, template: Environment, data: dict[str, Any]) -> Environment:
    repository = re.sub(r"[^a-z0-9]+", "-", data["repository"].split("/")[1].lower())
    name = f"pr-{data['number']}-{repository}"[:40].rstrip("-")
    environment = await create_environment(session, template.project, name)
    environment.preview_of = template.id
    environment.preview_repository, environment.preview_number = data["repository"], data["number"]

    resources: dict[Any, Resource] = {}
    originals = await session.scalars(select(Resource).where(Resource.environment_id == template.id))
    for original in originals.all():
        if original.status != "deleting":
            resources[original.id] = await create_resource(session, environment, original.name, original.kind)
    applications = await session.scalars(
        select(Application).where(Application.environment_id == template.id, ~Application.deleting)
    )
    for source in applications.all():
        config = AppConfig.model_validate(source).model_dump()
        # Deployed by pull request events instead of pushes.
        body = AppCreate(**{**config, "name": source.name, "auto_deploy": False})
        application = await create_application(session, environment, body)
        for row in await session.scalars(select(Variable).where(Variable.application_id == source.id)):
            session.add(
                Variable(
                    application_id=application.id,
                    name=row.name,
                    value=row.value,
                    is_secret=row.is_secret,
                    is_build=row.is_build,
                )
            )
        for original in resources:
            for item in (await session.get_one(Resource, original)).links:
                if item.application_id == source.id:
                    await link(session, application, resources[original], item.variable, item.scheme)
    await session.flush()
    return environment


@periodic(15)
async def sweep() -> None:
    """Delete expired previews step by step: applications, then resources, then the environment."""
    async with session_scope() as session:
        expired = await session.scalars(
            select(Environment).where(
                Environment.preview_repository.is_not(None), Environment.expires_at <= utcnow()
            )
        )
        for environment in expired.all():
            applications = (
                await session.scalars(select(Application).where(Application.environment_id == environment.id))
            ).all()
            for application in applications:
                if not application.deleting:
                    await delete_application(session, application, delete_volumes=True)
            if applications:
                continue
            resources = (
                await session.scalars(select(Resource).where(Resource.environment_id == environment.id))
            ).all()
            for resource in resources:
                # Also "failed": retried on every round, for example while the database server is down.
                if resource.status != "deleting":
                    await delete_resource(session, resource)
            if not resources:
                await delete_environment(session, environment)
