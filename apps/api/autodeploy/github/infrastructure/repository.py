from datetime import datetime

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from autodeploy.github.core.domain.entities import DeliveryID, Installation, InstallationID, WebhookEvent
from autodeploy.github.core.domain.repository import IInstallationRepository, IWebhookEventRepository
from autodeploy.github.infrastructure.orm import GitHubEventORM, GitHubInstallationORM


def _installation(model: GitHubInstallationORM) -> Installation:
    return Installation(id=InstallationID(model.id), account=model.account, suspended=model.suspended)


class SAInstallationRepository(IInstallationRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, id: InstallationID) -> Installation | None:
        model = await self._session.get(GitHubInstallationORM, id.value)
        return _installation(model) if model else None

    async def list_all(self) -> list[Installation]:
        query = select(GitHubInstallationORM).order_by(GitHubInstallationORM.account)
        return [_installation(model) for model in await self._session.scalars(query)]

    async def save(self, installation: Installation) -> None:
        values = {"account": installation.account, "suspended": installation.suspended}
        statement = insert(GitHubInstallationORM).values(id=installation.id.value, **values)
        await self._session.execute(statement.on_conflict_do_update(index_elements=["id"], set_=values))

    async def delete(self, id: InstallationID) -> None:
        await self._session.execute(delete(GitHubInstallationORM).where(GitHubInstallationORM.id == id.value))

    async def keep_only(self, ids: set[InstallationID]) -> None:
        keys = [id.value for id in ids]
        await self._session.execute(
            delete(GitHubInstallationORM).where(GitHubInstallationORM.id.not_in(keys))
        )


class SAWebhookEventRepository(IWebhookEventRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_new(self, event: WebhookEvent) -> bool:
        statement = insert(GitHubEventORM).values(
            delivery_id=event.id.value,
            event=event.event,
            repository=event.repository,
            result=event.result,
            created_at=event.created_at,
        )
        inserted = await self._session.scalar(
            statement.on_conflict_do_nothing().returning(GitHubEventORM.delivery_id)
        )
        return inserted is not None

    async def record_result(self, id: DeliveryID, result: str) -> None:
        await self._session.execute(
            update(GitHubEventORM).where(GitHubEventORM.delivery_id == id.value).values(result=result)
        )

    async def list_newest(self, limit: int) -> list[WebhookEvent]:
        query = select(GitHubEventORM).order_by(GitHubEventORM.created_at.desc()).limit(limit)
        return [
            WebhookEvent(
                id=DeliveryID(model.delivery_id),
                event=model.event,
                repository=model.repository,
                result=model.result,
                created_at=model.created_at,
            )
            for model in await self._session.scalars(query)
        ]

    async def purge(self, before: datetime) -> None:
        await self._session.execute(delete(GitHubEventORM).where(GitHubEventORM.created_at < before))
