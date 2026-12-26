import re
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from autodeploy.core.crypto import decrypt, encrypt
from autodeploy.core.db import utcnow
from autodeploy.core.errors import AppError, ConflictError, NotFoundError
from autodeploy.core.jobs import enqueue
from autodeploy.identity.settings import load_settings
from autodeploy.networking.models import Domain
from autodeploy.networking.service import add_domain, remove_domain
from autodeploy.projects.models import Application, Environment, Project, Variable
from autodeploy.projects.schemas import AppConfig, AppCreate, VariableIn, VariableOut
from autodeploy.resources.models import Resource

_ENV_LINE = re.compile(r"\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*")


async def create_project(session: AsyncSession, name: str, description: str) -> Project:
    if await session.scalar(select(Project.id).where(Project.name == name)):
        raise ConflictError(f"A project named {name} already exists")
    project = Project(name=name, description=description, environments=[])
    project.environments.append(Environment(name="production", applications=[]))
    session.add(project)
    await session.flush()
    return project


async def delete_project(session: AsyncSession, project: Project) -> None:
    for environment in await session.scalars(select(Environment).where(Environment.project_id == project.id)):
        await delete_environment(session, environment)
    await session.flush()
    await session.delete(project)


async def create_environment(session: AsyncSession, project: Project, name: str) -> Environment:
    query = select(Environment.id).where(Environment.project_id == project.id, Environment.name == name)
    if await session.scalar(query):
        raise ConflictError(f"An environment named {name} already exists")
    environment = Environment(name=name, project=project, applications=[])
    session.add(environment)
    await session.flush()
    return environment


async def delete_environment(session: AsyncSession, environment: Environment) -> None:
    if environment.preview_repository and not (environment.expires_at and environment.expires_at <= utcnow()):
        environment.expires_at = utcnow()  # github.previews deletes everything in it
        return
    if await session.scalar(select(Environment.id).where(Environment.preview_of == environment.id).limit(1)):
        raise ConflictError(f"Delete the pull request previews of {environment.name} first")
    names = (
        await session.scalars(select(Application.name).where(Application.environment_id == environment.id))
    ).all()
    if names:
        raise ConflictError(f"Delete the applications in {environment.name} first: {', '.join(names)}")
    if await session.scalar(select(Resource.id).where(Resource.environment_id == environment.id).limit(1)):
        raise ConflictError(f"Delete the databases and queues in {environment.name} first")
    await session.delete(environment)
    await enqueue(session, "environment.cleanup", {"network": environment.network}, max_attempts=5)


async def update_environment(session: AsyncSession, environment: Environment, previews_enabled: bool) -> None:
    if environment.preview_repository:
        raise ConflictError("This environment is a preview itself")
    if previews_enabled:
        query = select(Environment.name).where(
            Environment.project_id == environment.project_id,
            Environment.previews_enabled,
            Environment.id != environment.id,
        )
        if other := await session.scalar(query):
            raise ConflictError(f"Previews are already created from {other}")
    environment.previews_enabled = previews_enabled


async def create_application(session: AsyncSession, environment: Environment, body: AppCreate) -> Application:
    query = select(Application.id).where(
        Application.environment_id == environment.id, Application.name == body.name
    )
    if await session.scalar(query):
        raise ConflictError(f"An application named {body.name} already exists in {environment.name}")
    application = Application(environment=environment, **body.model_dump())
    session.add(application)
    await session.flush()
    if application.port and (await load_settings(session)).apps_domain:
        await add_domain(session, application, None, https=True)
    return application


async def get_application(session: AsyncSession, application_id: UUID) -> Application:
    application = await session.get(Application, application_id)
    if application is None or application.deleting:
        raise NotFoundError("Application not found")
    return application


def update_application(application: Application, changes: dict[str, object]) -> None:
    """Validate the result of the change, not the change alone: fields depend on each other."""
    current = AppConfig.model_validate(application).model_dump()
    merged = AppConfig.model_validate({**current, **changes}).model_dump()
    for field, value in merged.items():
        setattr(application, field, value)


async def delete_application(session: AsyncSession, application: Application, delete_volumes: bool) -> None:
    application.deleting = True
    # Now, not by cascade: their DNS records have to go too.
    for domain in await session.scalars(select(Domain).where(Domain.application_id == application.id)):
        await remove_domain(session, domain)
    payload = {"application_id": str(application.id), "delete_volumes": delete_volumes}
    await enqueue(session, "application.delete", payload, key=f"app:{application.id}", max_attempts=5)


# --- variables


async def _variables(session: AsyncSession, application_id: UUID) -> dict[str, Variable]:
    rows = await session.scalars(
        select(Variable).where(Variable.application_id == application_id).order_by(Variable.name)
    )
    return {row.name: row for row in rows}


async def list_variables(session: AsyncSession, application_id: UUID) -> list[VariableOut]:
    return [
        VariableOut(
            name=row.name,
            is_secret=row.is_secret,
            is_build=row.is_build,
            value=None if row.is_secret else decrypt(row.value),
        )
        for row in (await _variables(session, application_id)).values()
    ]


async def snapshot_variables(session: AsyncSession, application_id: UUID) -> dict[str, dict[str, Any]]:
    """Decrypted values, for the deployment engine only."""
    return {
        name: {"value": decrypt(row.value), "secret": row.is_secret, "build": row.is_build}
        for name, row in (await _variables(session, application_id)).items()
    }


async def replace_variables(session: AsyncSession, application_id: UUID, wanted: list[VariableIn]) -> None:
    """Make the stored variables equal `wanted`. A value of None keeps the stored one."""
    names = [item.name for item in wanted]
    if duplicates := {name for name in names if names.count(name) > 1}:
        raise AppError(f"Duplicate variables: {', '.join(sorted(duplicates))}")
    existing = await _variables(session, application_id)
    for name in existing.keys() - set(names):
        await session.delete(existing[name])
    for item in wanted:
        await _put_variable(session, application_id, existing.get(item.name), item)


async def import_variables(session: AsyncSession, application_id: UUID, text: str, is_secret: bool) -> int:
    """Add or overwrite variables from .env text; the others stay."""
    parsed = parse_env(text)
    existing = await _variables(session, application_id)
    for name, value in parsed.items():
        is_build = name in existing and existing[name].is_build
        item = VariableIn(name=name, value=value, is_secret=is_secret, is_build=is_build)
        await _put_variable(session, application_id, existing.get(name), item)
    return len(parsed)


async def _put_variable(
    session: AsyncSession, application_id: UUID, row: Variable | None, item: VariableIn
) -> None:
    if row is None:
        if item.value is None:
            raise AppError(f"{item.name} has no value")
        row = Variable(application_id=application_id, name=item.name, value="", is_secret=item.is_secret)
        session.add(row)
    elif row.is_secret and not item.is_secret and item.value is None:
        raise AppError(f"Enter a new value for {item.name} to stop treating it as a secret")
    row.is_secret, row.is_build = item.is_secret, item.is_build
    if item.value is not None:
        row.value = encrypt(item.value)


def parse_env(text: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = _ENV_LINE.fullmatch(line)
        if not match:
            raise AppError(f"Line {number} is not NAME=value")
        name, value = match.groups()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            quote, value = value[0], value[1:-1]
            if quote == '"':
                value = value.replace("\\n", "\n").replace('\\"', '"')
        else:
            value = re.split(r"\s+#", value, maxsplit=1)[0]
        result[name] = value
    return result
