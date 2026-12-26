from abc import ABC, abstractmethod

from autodeploy.shared.core.application.commands import Command
from autodeploy.shared.core.application.queries import Query


class CommandHandler[C: Command, R](ABC):
    @abstractmethod
    async def handle(self, cmd: C) -> R: ...


class QueryHandler[Q: Query, R](ABC):
    @abstractmethod
    async def handle(self, query: Q) -> R: ...
