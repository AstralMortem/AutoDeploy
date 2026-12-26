from typing import Annotated

from autodeploy.deployments.core.application.handlers.deployments import (
    CancelDeploymentCommandHandler,
    DeployCommandHandler,
    GetDeploymentProgressQueryHandler,
    GetDeploymentQueryHandler,
    ListDeploymentsQueryHandler,
    RollBackCommandHandler,
)
from autodeploy.shared.infrastructure.crypto import get_cipher
from autodeploy.shared.presentation.http.wiring import provide
from autodeploy.unit_of_work import SAUnitOfWork

ListDeployments = Annotated[
    ListDeploymentsQueryHandler, provide(lambda: ListDeploymentsQueryHandler(SAUnitOfWork()))
]
GetDeployment = Annotated[
    GetDeploymentQueryHandler, provide(lambda: GetDeploymentQueryHandler(SAUnitOfWork()))
]
GetProgress = Annotated[
    GetDeploymentProgressQueryHandler, provide(lambda: GetDeploymentProgressQueryHandler(SAUnitOfWork()))
]
Deploy = Annotated[DeployCommandHandler, provide(lambda: DeployCommandHandler(SAUnitOfWork(), get_cipher()))]
CancelDeployment = Annotated[
    CancelDeploymentCommandHandler, provide(lambda: CancelDeploymentCommandHandler(SAUnitOfWork()))
]
RollBack = Annotated[RollBackCommandHandler, provide(lambda: RollBackCommandHandler(SAUnitOfWork()))]
