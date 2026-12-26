from typing import Protocol

from autodeploy.networking.core.domain.repository import IDomainRepository
from autodeploy.projects.core.domain.repository import (
    IApplicationRepository,
    IEnvironmentRepository,
    IProjectRepository,
    IVariableRepository,
)
from autodeploy.resources.core.domain.repository import IResourceRepository
from autodeploy.shared.core.application.ports.uow import IUnitOfWork


class IApplicationsUnitOfWork(IUnitOfWork, Protocol):
    """All that a module needs which only looks applications up."""

    @property
    def applications(self) -> IApplicationRepository: ...


class IProjectsUnitOfWork(IApplicationsUnitOfWork, Protocol):
    @property
    def projects(self) -> IProjectRepository: ...
    @property
    def environments(self) -> IEnvironmentRepository: ...
    @property
    def variables(self) -> IVariableRepository: ...
    @property
    def domains(self) -> IDomainRepository: ...
    @property
    def resources(self) -> IResourceRepository: ...
