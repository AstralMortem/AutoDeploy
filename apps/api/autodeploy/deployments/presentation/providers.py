from typing import Annotated

from autodeploy.deployments.core.application.handlers.deployments import (
    CancelDeploymentCommandHandler,
    DeployCommandHandler,
    GetDeploymentProgressQueryHandler,
    GetDeploymentQueryHandler,
    ListDeploymentsQueryHandler,
    RollBackCommandHandler,
)
from autodeploy.deployments.core.application.handlers.jobs import (
    CancelJobRunCommandHandler,
    GetJobRunQueryHandler,
    ListJobRunsQueryHandler,
    ListJobsQueryHandler,
    StartJobCommandHandler,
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
ListJobs = Annotated[ListJobsQueryHandler, provide(lambda: ListJobsQueryHandler(SAUnitOfWork()))]
ListJobRuns = Annotated[ListJobRunsQueryHandler, provide(lambda: ListJobRunsQueryHandler(SAUnitOfWork()))]
GetJobRun = Annotated[GetJobRunQueryHandler, provide(lambda: GetJobRunQueryHandler(SAUnitOfWork()))]
StartJob = Annotated[StartJobCommandHandler, provide(lambda: StartJobCommandHandler(SAUnitOfWork()))]
CancelJobRun = Annotated[
    CancelJobRunCommandHandler, provide(lambda: CancelJobRunCommandHandler(SAUnitOfWork()))
]
