from sqlalchemy import select

from autodeploy.networking.core.domain.entities import DnsRecord, Domain
from autodeploy.networking.core.domain.ids import DomainID
from autodeploy.networking.core.domain.repository import IDomainRepository
from autodeploy.networking.infrastructure.orm import DomainORM
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.shared.infrastructure.db.repository import BaseSARepository


class SADomainRepository(BaseSARepository[Domain, DomainORM, DomainID], IDomainRepository):
    orm_model = DomainORM

    def map_to_entity(self, model: DomainORM) -> Domain:
        record = None
        if model.cloudflare_zone and model.cloudflare_record:
            record = DnsRecord(zone=model.cloudflare_zone, id=model.cloudflare_record)
        return Domain(
            id=DomainID(model.id),
            application_id=ApplicationID(model.application_id),
            hostname=model.hostname,
            https=model.https,
            created_at=model.created_at,
            verified=model.verified,
            message=model.message,
            record=record,
        )

    def update_model(self, model: DomainORM, entity: Domain) -> None:
        model.application_id = entity.application_id.value
        model.hostname = entity.hostname
        model.https = entity.https
        model.created_at = entity.created_at
        model.verified = entity.verified
        model.message = entity.message
        model.cloudflare_zone = entity.record.zone if entity.record else None
        model.cloudflare_record = entity.record.id if entity.record else None

    async def list_for(self, application_id: ApplicationID) -> list[Domain]:
        query = select(DomainORM).where(DomainORM.application_id == application_id.value)
        return await self._all(query.order_by(DomainORM.created_at))

    async def list_unverified(self) -> list[Domain]:
        return await self._all(select(DomainORM).where(~DomainORM.verified))

    async def list_with_certificate(self) -> list[Domain]:
        return await self._all(select(DomainORM).where(DomainORM.https, DomainORM.verified))

    async def is_taken(self, hostname: str) -> bool:
        return await self._exists(select(DomainORM.id).where(DomainORM.hostname == hostname))
