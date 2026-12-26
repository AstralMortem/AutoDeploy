"""Imports every model so SQLAlchemy and Alembic see the full schema."""

from autodeploy.core.db import Base
from autodeploy.core.jobs import Job
from autodeploy.deployments.models import Deployment, DeploymentLog
from autodeploy.identity.models import FailedLogin, Session, Setting, User
from autodeploy.projects.models import Application, Environment, Project, Variable

__all__ = [
    "Application",
    "Base",
    "Deployment",
    "DeploymentLog",
    "Environment",
    "FailedLogin",
    "Job",
    "Project",
    "Session",
    "Setting",
    "User",
    "Variable",
]
