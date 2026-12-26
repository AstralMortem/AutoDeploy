"""Imports every ORM model, so that SQLAlchemy and Alembic see the full schema."""

from autodeploy.deployments.infrastructure import orm as deployments
from autodeploy.github.infrastructure import orm as github
from autodeploy.identity.infrastructure import orm as identity
from autodeploy.networking.infrastructure import orm as networking
from autodeploy.observability.infrastructure import orm as observability
from autodeploy.operations.infrastructure import orm as operations
from autodeploy.projects.infrastructure import orm as projects
from autodeploy.resources.infrastructure import orm as resources
from autodeploy.shared.infrastructure import jobs
from autodeploy.shared.infrastructure.db.orm import BaseORM

__all__ = [
    "BaseORM",
    "deployments",
    "github",
    "identity",
    "jobs",
    "networking",
    "observability",
    "operations",
    "projects",
    "resources",
]
