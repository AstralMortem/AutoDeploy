"""Imports every model so SQLAlchemy and Alembic see the full schema."""

from autodeploy.core.db import Base
from autodeploy.core.jobs import Job
from autodeploy.deployments.models import Deployment, DeploymentLog
from autodeploy.github.models import GitHubEvent, GitHubInstallation
from autodeploy.identity.models import FailedLogin, Session, Setting, User
from autodeploy.networking.models import Domain
from autodeploy.projects.models import Application, Environment, Project, Variable
from autodeploy.resources.models import Resource, ResourceLink

__all__ = [
    "Application",
    "Base",
    "Deployment",
    "DeploymentLog",
    "Domain",
    "Environment",
    "FailedLogin",
    "GitHubEvent",
    "GitHubInstallation",
    "Job",
    "Project",
    "Resource",
    "ResourceLink",
    "Session",
    "Setting",
    "User",
    "Variable",
]
