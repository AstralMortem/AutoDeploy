from dataclasses import dataclass

from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.shared.core.application.queries import Query


@dataclass(slots=True, frozen=True)
class GetServerStatusQuery(Query):
    pass


@dataclass(slots=True, frozen=True)
class ReadContainerLogsQuery(Query):
    application_id: ApplicationID
    tail: int
