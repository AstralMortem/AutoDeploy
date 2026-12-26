from typing import Annotated

from autodeploy.runtime.core.application.handlers.server import GetServerStatusQueryHandler
from autodeploy.shared.presentation.http.wiring import provide
from autodeploy.unit_of_work import SAUnitOfWork

GetServerStatus = Annotated[
    GetServerStatusQueryHandler, provide(lambda: GetServerStatusQueryHandler(SAUnitOfWork()))
]
