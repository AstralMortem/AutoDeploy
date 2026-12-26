from collections.abc import Iterable
from datetime import datetime
from typing import Any

from sqlalchemy import case, delete, select, update
from sqlalchemy.dialects.postgresql import insert

from autodeploy.observability.core.domain.alerts import AlertRule, RuleContent
from autodeploy.observability.core.domain.entities import Dashboard, Issue
from autodeploy.observability.core.domain.enums import IssueLevel, IssueStatus
from autodeploy.observability.core.domain.ids import AlertRuleID, DashboardID, IssueID
from autodeploy.observability.core.domain.reports import ErrorReport
from autodeploy.observability.core.domain.repository import (
    IAlertRuleRepository,
    IDashboardRepository,
    IIssueRepository,
)
from autodeploy.observability.core.domain.value_objects import DashboardContent
from autodeploy.observability.infrastructure.orm import AlertRuleORM, DashboardORM, IssueEventORM, IssueORM
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.shared.infrastructure.db.repository import BaseSARepository

KEEP_EVENTS = 10  # of one issue
KEEP_ISSUES = 500  # of one application


class SADashboardRepository(BaseSARepository[Dashboard, DashboardORM, DashboardID], IDashboardRepository):
    orm_model = DashboardORM

    def map_to_entity(self, model: DashboardORM) -> Dashboard:
        return Dashboard(
            id=DashboardID(model.id),
            name=model.name,
            description=model.description,
            content=DashboardContent.from_dict(model.content),
            created_at=model.created_at,
        )

    def update_model(self, model: DashboardORM, entity: Dashboard) -> None:
        model.name = entity.name
        model.description = entity.description
        model.content = entity.content.to_dict()
        model.created_at = entity.created_at

    async def list_all(self) -> list[Dashboard]:
        return await self._all(select(DashboardORM).order_by(DashboardORM.name))


class SAAlertRuleRepository(BaseSARepository[AlertRule, AlertRuleORM, AlertRuleID], IAlertRuleRepository):
    orm_model = AlertRuleORM

    def map_to_entity(self, model: AlertRuleORM) -> AlertRule:
        return AlertRule(
            id=AlertRuleID(model.id),
            name=model.name,
            enabled=model.enabled,
            content=RuleContent.from_dict(model.content),
            created_at=model.created_at,
        )

    def update_model(self, model: AlertRuleORM, entity: AlertRule) -> None:
        model.name = entity.name
        model.enabled = entity.enabled
        model.content = entity.content.to_dict()
        model.created_at = entity.created_at

    async def list_all(self) -> list[AlertRule]:
        return await self._all(select(AlertRuleORM).order_by(AlertRuleORM.name))


class SAIssueRepository(BaseSARepository[Issue, IssueORM, IssueID], IIssueRepository):
    orm_model = IssueORM

    def map_to_entity(self, model: IssueORM) -> Issue:
        return Issue(
            id=IssueID(model.id),
            application_id=ApplicationID(model.application_id),
            title=model.title,
            culprit=model.culprit,
            level=IssueLevel(model.level),
            status=IssueStatus(model.status),
            count=model.count,
            first_seen=model.created_at,
            last_seen=model.last_seen,
            release=model.release,
        )

    def update_model(self, model: IssueORM, entity: Issue) -> None:
        model.status = entity.status.value  # the rest is counted by `record`

    async def record(self, application_id: ApplicationID, report: ErrorReport, now: datetime) -> None:
        newest = {
            "title": report.title,
            "culprit": report.culprit,
            "level": report.level.value,
            "release": report.release,
            "last_seen": now,
        }
        reopened = case(
            (IssueORM.status == IssueStatus.RESOLVED.value, IssueStatus.OPEN.value), else_=IssueORM.status
        )
        announced = case((IssueORM.status == IssueStatus.RESOLVED.value, False), else_=IssueORM.announced)
        query = (
            insert(IssueORM)
            .values(
                application_id=application_id.value,
                fingerprint=report.fingerprint,
                status=IssueStatus.OPEN.value,
                count=1,
                announced=False,
                created_at=now,
                **newest,
            )
            .on_conflict_do_update(
                index_elements=["application_id", "fingerprint"],
                set_={**newest, "count": IssueORM.count + 1, "status": reopened, "announced": announced},
            )
            .returning(IssueORM.id, IssueORM.count)
        )
        issue_id, count = (await self._session.execute(query)).one()
        self._session.add(IssueEventORM(issue_id=issue_id, created_at=now, content=report.content))
        await self._session.flush()
        if count == 1:
            await self._drop_all_but(
                KEEP_ISSUES, IssueORM, IssueORM.application_id == application_id.value, IssueORM.last_seen
            )
        else:
            await self._drop_all_but(
                KEEP_EVENTS, IssueEventORM, IssueEventORM.issue_id == issue_id, IssueEventORM.id
            )

    async def _drop_all_but(self, number: int, model: Any, chosen: Any, order: Any) -> None:
        extra = select(model.id).where(chosen).order_by(order.desc()).offset(number)
        await self._session.execute(delete(model).where(model.id.in_(extra)))

    async def list_newest(
        self,
        limit: int,
        *,
        status: IssueStatus,
        application_ids: Iterable[ApplicationID] | None,
    ) -> list[Issue]:
        query = select(IssueORM).where(IssueORM.status == status.value)
        if application_ids is not None:
            query = query.where(IssueORM.application_id.in_({id.value for id in application_ids}))
        return await self._all(query.order_by(IssueORM.last_seen.desc()).limit(limit))

    async def list_events(self, id: IssueID) -> list[tuple[datetime, dict[str, Any]]]:
        query = select(IssueEventORM).where(IssueEventORM.issue_id == id.value)
        found = await self._session.scalars(query.order_by(IssueEventORM.id.desc()))
        return [(event.created_at, event.content) for event in found]

    async def take_unannounced(self) -> list[Issue]:
        query = update(IssueORM).where(~IssueORM.announced).values(announced=True).returning(IssueORM)
        found = [self.map_to_entity(model) for model in await self._session.scalars(query)]
        return [issue for issue in found if issue.status is IssueStatus.OPEN]

    async def purge(self, before: datetime) -> None:
        await self._session.execute(delete(IssueORM).where(IssueORM.last_seen < before))
