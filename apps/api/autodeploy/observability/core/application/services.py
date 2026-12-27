"""What other modules use: the DSN for errors, and saving dashboards and alert rules by their name."""

import hmac

from autodeploy.observability.core.application.commands import CreateDashboardCommand, SaveAlertRuleCommand
from autodeploy.observability.core.application.ports import IObservabilityUnitOfWork
from autodeploy.observability.core.domain.alerts import AlertRule
from autodeploy.observability.core.domain.entities import Dashboard
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.shared.core.application.ports.cipher import ICipher

# Traefik is in every environment's network, and passes on nothing but the path for errors.
INTERNAL_HOST = "http://ad-traefik"


def error_key(cipher: ICipher, id: ApplicationID) -> str:
    """Derived, so nothing has to be stored or created.
    shortcut: a leaked key cannot be replaced on its own, store keys when somebody needs that."""
    return cipher.sign(f"errors:{id}")[:32]


def is_error_key(cipher: ICipher, id: ApplicationID, key: str) -> bool:
    return hmac.compare_digest(error_key(cipher, id).encode(), key.encode())


def error_dsn(cipher: ICipher, id: ApplicationID, origin: str = INTERNAL_HOST) -> str:
    """SDKs accept only a number as the project, so the id is written as one."""
    scheme, host = origin.split("://")
    return f"{scheme}://{error_key(cipher, id)}@{host}/{id.value.int}"


async def put_dashboard(uow: IObservabilityUnitOfWork, cmd: CreateDashboardCommand) -> None:
    """Replaces the one with this name."""
    for dashboard in await uow.dashboards.list_all():
        if dashboard.name == cmd.name:
            dashboard.change(name=cmd.name, description=cmd.description, content=cmd.content)
            return await uow.dashboards.update(dashboard)
    await uow.dashboards.add(
        Dashboard.create(name=cmd.name, description=cmd.description, content=cmd.content)
    )


async def put_alert_rule(uow: IObservabilityUnitOfWork, cmd: SaveAlertRuleCommand) -> None:
    """Replaces the one with this name. The query is not tried: a broken one shows as failed under Alerts."""
    for rule in await uow.alert_rules.list_all():
        if rule.name == cmd.name:
            rule.change(name=cmd.name, enabled=cmd.enabled, content=cmd.content)
            return await uow.alert_rules.update(rule)
    await uow.alert_rules.add(AlertRule.create(name=cmd.name, enabled=cmd.enabled, content=cmd.content))
