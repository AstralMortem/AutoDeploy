import asyncio
import secrets
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from autodeploy.core.crypto import decrypt, encrypt
from autodeploy.core.db import session_scope
from autodeploy.core.errors import AppError, ConflictError
from autodeploy.core.jobs import enqueue
from autodeploy.identity.settings import load
from autodeploy.projects.models import Application, Environment
from autodeploy.resources.models import Resource, ResourceLink
from autodeploy.resources.providers import PROVIDERS
from autodeploy.resources.status import ServicesStatus


async def create_resource(session: AsyncSession, environment: Environment, name: str, kind: str) -> Resource:
    status = await load(session, "services", ServicesStatus)
    if status is None or not status.services[kind].installed:
        raise ConflictError(f"{kind} is not installed. Enable the services profile, see docs/operations.md")
    query = select(Resource.id).where(Resource.environment_id == environment.id, Resource.name == name)
    if await session.scalar(query):
        raise ConflictError(f"A resource named {name} already exists in {environment.name}")
    # URL-safe on purpose: the password goes into connection URLs and DDL unescaped.
    resource = Resource(
        environment=environment, name=name, kind=kind, password=encrypt(secrets.token_urlsafe(24)), links=[]
    )
    session.add(resource)
    await session.flush()
    await _submit(session, resource, "resource.provision")
    return resource


async def _submit(session: AsyncSession, resource: Resource, kind: str) -> None:
    payload = {"resource_id": str(resource.id)}
    await enqueue(session, kind, payload, key=f"resource:{resource.id}", max_attempts=4)


async def rotate(session: AsyncSession, resource: Resource) -> None:
    """New password. The job sets it and restarts every application that uses it."""
    if resource.status not in ("ready", "failed"):
        raise ConflictError(f"The resource is {resource.status}")
    resource.password = encrypt(secrets.token_urlsafe(24))
    resource.status = "provisioning"
    await _submit(session, resource, "resource.provision")


async def delete_resource(session: AsyncSession, resource: Resource) -> None:
    if resource.links:
        users = ", ".join(sorted({link.application.name for link in resource.links}))
        raise ConflictError(f"Still used by {users}. Detach it there first")
    resource.status = "deleting"
    await _submit(session, resource, "resource.remove")


async def link(
    session: AsyncSession,
    application: Application,
    resource: Resource,
    variable: str | None,
    scheme: str | None,
) -> ResourceLink:
    provider = PROVIDERS[resource.kind]
    if resource.environment_id != application.environment_id:
        raise AppError("The resource belongs to another environment")
    if resource.status == "deleting":
        raise ConflictError("The resource is being deleted")
    if scheme and scheme not in provider.schemes:
        raise AppError(f"Scheme must be one of {', '.join(provider.schemes)}")
    variable = variable or provider.variable
    query = select(ResourceLink.id).where(
        ResourceLink.application_id == application.id, ResourceLink.variable == variable
    )
    if await session.scalar(query):
        raise ConflictError(f"{variable} is already provided by another resource")
    row = ResourceLink(
        application=application, resource=resource, variable=variable, scheme=scheme or provider.schemes[0]
    )
    session.add(row)
    await session.flush()
    return row


async def wait_for_resources(application_id: UUID, seconds: float = 60) -> None:
    """Resources created together with the application may need a moment."""
    query = (
        select(Resource.id)
        .join(Resource.links)
        .where(ResourceLink.application_id == application_id, Resource.status == "provisioning")
        .limit(1)
    )
    for _ in range(int(seconds)):
        async with session_scope() as session:
            if await session.scalar(query) is None:
                return
        await asyncio.sleep(1)


async def linked_variables(session: AsyncSession, application_id: UUID) -> dict[str, str]:
    """What the application's resources inject. Refuses while one of them is not ready."""
    result: dict[str, str] = {}
    links = await session.scalars(select(ResourceLink).where(ResourceLink.application_id == application_id))
    for row in links:
        resource = row.resource
        if resource.status != "ready":
            raise AppError(f"{resource.kind} resource {resource.name} is {resource.status}")
        password = decrypt(resource.password)
        result |= PROVIDERS[resource.kind].variables(row.variable, row.scheme, resource.identifier, password)
    return result
