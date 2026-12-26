"""Worker only."""

import asyncio
from uuid import UUID

import structlog
from sqlalchemy import select

from autodeploy.core.crypto import decrypt
from autodeploy.core.db import session_scope
from autodeploy.core.jobs import JobContext, job, periodic
from autodeploy.deployments.service import redeploy_active
from autodeploy.identity.settings import load, save
from autodeploy.infrastructure.docker import get_docker
from autodeploy.resources.models import Resource
from autodeploy.resources.providers import PROVIDERS
from autodeploy.resources.status import ServicesStatus, ServiceStatus

log = structlog.get_logger("autodeploy.resources")


async def _get(ctx: JobContext) -> Resource | None:
    async with session_scope() as session:
        return await session.get(Resource, UUID(ctx.payload["resource_id"]))


async def _fail(resource: Resource, error: Exception) -> None:
    async with session_scope() as session:
        row = await session.get_one(Resource, resource.id)
        row.status, row.error = "failed", f"{type(error).__name__}: {error}"[:1000]


@job("resource.provision")
async def provision(ctx: JobContext) -> None:
    resource = await _get(ctx)
    if resource is None:
        return
    try:
        await PROVIDERS[resource.kind].provision(resource.identifier, decrypt(resource.password))
    except Exception as error:
        await _fail(resource, error)
        raise
    async with session_scope() as session:
        row = await session.get_one(Resource, resource.id)
        row.status, row.error = "ready", None
        await session.flush()
        # After a rotation, running containers still hold the old password.
        for application in {link.application for link in row.links}:
            await redeploy_active(session, application, trigger="credentials")


@job("resource.remove")
async def remove(ctx: JobContext) -> None:
    resource = await _get(ctx)
    if resource is None:
        return
    try:
        await PROVIDERS[resource.kind].remove(resource.identifier)
    except Exception as error:
        await _fail(resource, error)
        raise
    async with session_scope() as session:
        await session.delete(await session.get_one(Resource, resource.id))


@periodic(20)
async def check_services() -> None:
    async def check(kind: str) -> ServiceStatus:
        provider = PROVIDERS[kind]
        if await get_docker().inspect(provider.container) is None:
            return ServiceStatus()
        try:
            await provider.ping()
        except Exception as error:
            return ServiceStatus(installed=True, error=f"{type(error).__name__}: {error}"[:300])
        return ServiceStatus(installed=True, healthy=True)

    results = await asyncio.gather(*(check(kind) for kind in PROVIDERS))
    async with session_scope() as session:
        await save(session, "services", ServicesStatus(services=dict(zip(PROVIDERS, results, strict=True))))


@periodic(60)
async def measure_usage() -> None:
    async with session_scope() as session:
        status = await load(session, "services", ServicesStatus)
        resources = (await session.scalars(select(Resource).where(Resource.status == "ready"))).all()
    for resource in resources:
        if status is None or not status.services[resource.kind].healthy:
            continue
        usage = await PROVIDERS[resource.kind].usage(resource.identifier)
        async with session_scope() as session:
            if row := await session.get(Resource, resource.id):
                row.usage = usage
