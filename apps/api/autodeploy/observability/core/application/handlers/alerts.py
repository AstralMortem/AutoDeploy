import asyncio
from datetime import datetime, timedelta

from autodeploy.observability.core.application.commands import (
    CheckAlertRulesCommand,
    DeleteAlertRuleCommand,
    SaveAlertRuleCommand,
)
from autodeploy.observability.core.application.exceptions import (
    AlertRuleNameTaken,
    AlertRuleNotFound,
    InvalidPanelQuery,
    NotInstalled,
    StackFailed,
)
from autodeploy.observability.core.application.ports import IObservabilityUnitOfWork, ITelemetry
from autodeploy.observability.core.application.queries import AlertRuleDTO, AlertRulesDTO, ListAlertRulesQuery
from autodeploy.observability.core.domain.alerts import AlertRule, RuleContent, RuleState, RuleStates
from autodeploy.observability.core.domain.enums import PanelKind, RuleStatus, Severity
from autodeploy.observability.core.domain.ids import AlertRuleID
from autodeploy.observability.core.domain.value_objects import Panel, PanelQuery
from autodeploy.operations.core.application.services import set_alert
from autodeploy.operations.core.domain.enums import EventLevel
from autodeploy.shared.core.application.handlers import CommandHandler, QueryHandler
from autodeploy.shared.core.domain import clock

PREFIX = "rule:"
LINK = "/alerts"
STACK_ALERT = "monitoring"
STACK_GRACE = timedelta(minutes=5)  # longer than a restart of the stack


async def _read(telemetry: ITelemetry, content: RuleContent) -> list[tuple[dict[str, str], float]]:
    """The current value of every series."""
    panel = Panel("rule", PanelKind.TABLE, source=content.source, queries=(PanelQuery(content.expression),))
    rows = (await telemetry.panel(panel, 1, {})).rows
    return [(row.labels, row.values[0]) for row in rows if row.values[0] is not None]


class ListAlertRulesQueryHandler(QueryHandler[ListAlertRulesQuery, AlertRulesDTO]):
    def __init__(self, uow: IObservabilityUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, query: ListAlertRulesQuery) -> AlertRulesDTO:
        async with self._uow:
            rules = await self._uow.alert_rules.list_all()
            states = await self._uow.settings.get(RuleStates) or RuleStates()
        return AlertRulesDTO(states.checked_at, [self._result(rule, states) for rule in rules])

    def _result(self, rule: AlertRule, states: RuleStates) -> AlertRuleDTO:
        state = states.rules.get(str(rule.id)) if rule.enabled else None
        status = state.status if state else RuleStatus.UNKNOWN if rule.enabled else RuleStatus.OFF
        state = state or RuleState()
        return AlertRuleDTO(
            id=rule.id.value,
            name=rule.name,
            enabled=rule.enabled,
            content=rule.content,
            status=status,
            error=state.error,
            breaches=state.breaches,
        )


class SaveAlertRuleCommandHandler(CommandHandler[SaveAlertRuleCommand, None]):
    def __init__(self, uow: IObservabilityUnitOfWork, telemetry: ITelemetry) -> None:
        self._uow = uow
        self._telemetry = telemetry

    async def handle(self, cmd: SaveAlertRuleCommand) -> None:
        try:
            await _read(self._telemetry, cmd.content)
        except NotInstalled, StackFailed:
            pass  # a rule can be changed or turned off while the stack is down
        async with self._uow:
            rules = await self._uow.alert_rules.list_all()
            if any(rule.name == cmd.name and rule.id != cmd.rule_id for rule in rules):
                raise AlertRuleNameTaken(f"A rule named {cmd.name} already exists")
            if cmd.rule_id is None:
                rule = AlertRule.create(name=cmd.name, enabled=cmd.enabled, content=cmd.content)
                await self._uow.alert_rules.add(rule)
            else:
                rule = await _get(self._uow, cmd.rule_id)
                rule.change(name=cmd.name, enabled=cmd.enabled, content=cmd.content)
                await self._uow.alert_rules.update(rule)
            await self._uow.commit()


class DeleteAlertRuleCommandHandler(CommandHandler[DeleteAlertRuleCommand, None]):
    """Its open alerts are closed by the next check."""

    def __init__(self, uow: IObservabilityUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: DeleteAlertRuleCommand) -> None:
        async with self._uow:
            await self._uow.alert_rules.delete(await _get(self._uow, cmd.rule_id))
            await self._uow.commit()


async def _get(uow: IObservabilityUnitOfWork, id: AlertRuleID) -> AlertRule:
    rule = await uow.alert_rules.get(id)
    if rule is None:
        raise AlertRuleNotFound("Alert rule not found")
    return rule


class CheckAlertRulesCommandHandler(CommandHandler[CheckAlertRulesCommand, None]):
    def __init__(self, uow: IObservabilityUnitOfWork, telemetry: ITelemetry) -> None:
        self._uow = uow
        self._telemetry = telemetry
        self._slots = asyncio.Semaphore(5)

    async def handle(self, cmd: CheckAlertRulesCommand) -> None:
        async with self._uow:
            rules = [rule for rule in await self._uow.alert_rules.list_all() if rule.enabled]
            old = await self._uow.settings.get(RuleStates) or RuleStates()
        now = clock.now()
        results = await asyncio.gather(
            *(self._check(rule, old.rules.get(str(rule.id), RuleState()), now) for rule in rules)
        )
        outage = next((result for result in results if isinstance(result, StackFailed)), None)
        new = RuleStates(
            checked_at=now,
            failing_since=(old.failing_since or now) if outage else None,
            rules={
                # Not knowing the values is no reason to open or close an alert.
                str(rule.id): old.rules.get(str(rule.id), RuleState())
                if isinstance(result, StackFailed)
                else result
                for rule, result in zip(rules, results, strict=True)
            },
        )
        async with self._uow:
            await self._apply(rules, new)
            down = new.failing_since and now - new.failing_since >= STACK_GRACE
            await set_alert(
                self._uow, STACK_ALERT, str(outage) if down else None, "Alert rules cannot be checked", LINK
            )
            await self._uow.settings.put(new)
            await self._uow.commit()

    async def _check(self, rule: AlertRule, old: RuleState, now: datetime) -> RuleState | StackFailed:
        try:
            async with self._slots:
                rows = await _read(self._telemetry, rule.content)
        except InvalidPanelQuery as error:
            return RuleState(error=str(error), breaches=old.breaches)
        except NotInstalled:
            return RuleState()
        except StackFailed as error:
            return error
        return old.next(rule.content, rows, now)

    async def _apply(self, rules: list[AlertRule], states: RuleStates) -> None:
        firing = {
            f"{PREFIX}{rule.id}:{breach.key}": (rule, breach)
            for rule in rules
            for breach in states.rules[str(rule.id)].breaches
            if breach.firing
        }
        known = await self._uow.events.list_open_keys(PREFIX)
        for key in known - firing.keys():
            await set_alert(self._uow, key, None, "")
        for key in firing.keys() - known:
            rule, breach = firing[key]
            title = f"{rule.name}: {breach.label}" if breach.label else rule.name
            level = EventLevel.ERROR if rule.content.severity is Severity.CRITICAL else EventLevel.WARNING
            await set_alert(self._uow, key, rule.content.explain(breach.value), title, LINK, level)
