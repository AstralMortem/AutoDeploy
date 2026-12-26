from autodeploy.projects.core.application.commands import (
    ImportVariablesCommand,
    ReplaceVariablesCommand,
    VariableInput,
)
from autodeploy.projects.core.application.exceptions import DuplicateVariables
from autodeploy.projects.core.application.ports import IProjectsUnitOfWork
from autodeploy.projects.core.application.queries import ListVariablesQuery, VariableResultDTO
from autodeploy.projects.core.application.services import get_application
from autodeploy.projects.core.domain.entities import Variable
from autodeploy.projects.core.domain.env_file import parse_env
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.shared.core.application.handlers import CommandHandler, QueryHandler
from autodeploy.shared.core.application.ports.cipher import ICipher


class ListVariablesQueryHandler(QueryHandler[ListVariablesQuery, list[VariableResultDTO]]):
    def __init__(self, uow: IProjectsUnitOfWork, cipher: ICipher) -> None:
        self._uow = uow
        self._cipher = cipher

    async def handle(self, query: ListVariablesQuery) -> list[VariableResultDTO]:
        async with self._uow:
            await get_application(self._uow, query.application_id)
            return [
                VariableResultDTO(
                    name=row.name,
                    value=None if row.is_secret else self._cipher.decrypt(row.value),
                    is_secret=row.is_secret,
                    is_build=row.is_build,
                )
                for row in await self._uow.variables.list_for(query.application_id)
            ]


async def _store(
    uow: IProjectsUnitOfWork,
    cipher: ICipher,
    application_id: ApplicationID,
    existing: Variable | None,
    item: VariableInput,
) -> None:
    value = None if item.value is None else cipher.encrypt(item.value)
    if existing is None:
        await uow.variables.add(
            Variable.create(
                application_id=application_id,
                name=item.name,
                value=value,
                is_secret=item.is_secret,
                is_build=item.is_build,
            )
        )
    else:
        existing.change(value=value, is_secret=item.is_secret, is_build=item.is_build)
        await uow.variables.update(existing)


class ReplaceVariablesCommandHandler(CommandHandler[ReplaceVariablesCommand, None]):
    """Makes the stored variables equal the given ones."""

    def __init__(self, uow: IProjectsUnitOfWork, cipher: ICipher) -> None:
        self._uow = uow
        self._cipher = cipher

    async def handle(self, cmd: ReplaceVariablesCommand) -> None:
        async with self._uow:
            await get_application(self._uow, cmd.application_id)
            names = [item.name for item in cmd.variables]
            if duplicates := {name for name in names if names.count(name) > 1}:
                raise DuplicateVariables(f"Duplicate variables: {', '.join(sorted(duplicates))}")
            existing = {row.name: row for row in await self._uow.variables.list_for(cmd.application_id)}
            for name in existing.keys() - set(names):
                await self._uow.variables.delete(existing[name])
            for item in cmd.variables:
                await _store(self._uow, self._cipher, cmd.application_id, existing.get(item.name), item)
            await self._uow.commit()


class ImportVariablesCommandHandler(CommandHandler[ImportVariablesCommand, int]):
    """Adds or overwrites variables from .env text; the others stay. Returns how many it read."""

    def __init__(self, uow: IProjectsUnitOfWork, cipher: ICipher) -> None:
        self._uow = uow
        self._cipher = cipher

    async def handle(self, cmd: ImportVariablesCommand) -> int:
        async with self._uow:
            await get_application(self._uow, cmd.application_id)
            parsed = parse_env(cmd.text)
            existing = {row.name: row for row in await self._uow.variables.list_for(cmd.application_id)}
            for name, value in parsed.items():
                row = existing.get(name)
                item = VariableInput(
                    name=name, value=value, is_secret=cmd.is_secret, is_build=row is not None and row.is_build
                )
                await _store(self._uow, self._cipher, cmd.application_id, row, item)
            await self._uow.commit()
        return len(parsed)
