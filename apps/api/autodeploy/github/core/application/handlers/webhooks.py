"""Webhooks are stored and queued by the API, and applied by the worker.

Each result is recorded in the transaction of its effects, so a retry never applies them twice.
"""

import hashlib
import hmac
import json
from datetime import timedelta
from typing import Any

from autodeploy.deployments.core.application.services import create_deployment
from autodeploy.deployments.core.domain.entities import Commit
from autodeploy.deployments.core.domain.enums import Trigger
from autodeploy.github.core.application.commands import (
    ApplyInstallationCommand,
    ApplyPushCommand,
    PurgeEventsCommand,
    ReceiveWebhookCommand,
    RenameRepositoryCommand,
)
from autodeploy.github.core.application.exceptions import InvalidSignature, InvalidWebhook
from autodeploy.github.core.application.ports import IGitHubUnitOfWork
from autodeploy.github.core.domain.entities import DeliveryID, WebhookEvent
from autodeploy.github.core.domain.settings import GitHubApp
from autodeploy.github.core.domain.webhooks import extract
from autodeploy.shared.core.application.handlers import CommandHandler
from autodeploy.shared.core.application.ports.cipher import ICipher
from autodeploy.shared.core.domain import clock


class ReceiveWebhookCommandHandler(CommandHandler[ReceiveWebhookCommand, bool]):
    """Queues the event once. False when this delivery was already received."""

    def __init__(self, uow: IGitHubUnitOfWork, cipher: ICipher) -> None:
        self._uow = uow
        self._cipher = cipher

    async def handle(self, cmd: ReceiveWebhookCommand) -> bool:
        async with self._uow:
            self._verify(await self._uow.settings.get(GitHubApp), cmd)
            if not cmd.delivery_id:
                raise InvalidWebhook("Missing delivery id")
            payload: dict[str, Any] = json.loads(cmd.body)
            repository = (payload.get("repository") or {}).get("full_name")
            event = WebhookEvent(id=DeliveryID(cmd.delivery_id), event=cmd.event, repository=repository)
            if not await self._uow.webhook_events.add_new(event):
                return False
            if (wanted := extract(cmd.event, payload)) is not None:
                job = {"delivery_id": cmd.delivery_id, "event": cmd.event, **wanted}
                await self._uow.jobs.enqueue("github.event", job, key=f"github:{repository}", max_attempts=3)
            await self._uow.commit()
        return True

    def _verify(self, app: GitHubApp | None, cmd: ReceiveWebhookCommand) -> None:
        if app is None:
            raise InvalidSignature("GitHub is not connected")
        secret = self._cipher.decrypt(app.webhook_secret).encode()
        digest = hmac.new(secret, cmd.body, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(f"sha256={digest}".encode(), cmd.signature.encode()):
            raise InvalidSignature("Invalid signature")


class ApplyPushCommandHandler(CommandHandler[ApplyPushCommand, None]):
    def __init__(self, uow: IGitHubUnitOfWork, cipher: ICipher) -> None:
        self._uow = uow
        self._cipher = cipher

    async def handle(self, cmd: ApplyPushCommand) -> None:
        commit = Commit(sha=cmd.commit, message=cmd.message, ref=cmd.branch)
        async with self._uow:
            applications = await self._uow.applications.list_auto_deployed(cmd.repository, cmd.branch)
            affected = [item for item in applications if item.config.watches(cmd.files)]
            for application in affected:
                await create_deployment(
                    self._uow,
                    self._cipher,
                    application,
                    trigger=Trigger.PUSH,
                    created_by=cmd.author,
                    commit=commit,
                )
            others = len(applications) - len(affected)
            await self._uow.webhook_events.record_result(
                cmd.delivery_id, f"{len(affected)} deployments, {others} not affected"
            )
            await self._uow.commit()


class ApplyInstallationCommandHandler(CommandHandler[ApplyInstallationCommand, None]):
    def __init__(self, uow: IGitHubUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: ApplyInstallationCommand) -> None:
        async with self._uow:
            if cmd.action == "deleted":
                await self._uow.installations.delete(cmd.installation.id)
            else:
                await self._uow.installations.save(cmd.installation)
            await self._uow.webhook_events.record_result(cmd.delivery_id, f"installation {cmd.action}")
            await self._uow.commit()


class RenameRepositoryCommandHandler(CommandHandler[RenameRepositoryCommand, None]):
    def __init__(self, uow: IGitHubUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: RenameRepositoryCommand) -> None:
        async with self._uow:
            await self._uow.applications.rename_repository(cmd.old, cmd.new)
            await self._uow.webhook_events.record_result(cmd.delivery_id, f"renamed {cmd.old}"[:200])
            await self._uow.commit()


class PurgeEventsCommandHandler(CommandHandler[PurgeEventsCommand, None]):
    def __init__(self, uow: IGitHubUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: PurgeEventsCommand) -> None:
        async with self._uow:
            await self._uow.webhook_events.purge(clock.now() - timedelta(days=30))
            await self._uow.commit()
