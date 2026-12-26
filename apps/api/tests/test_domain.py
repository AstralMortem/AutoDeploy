"""Rules of the core, without a database."""

import pytest

from autodeploy.deployments.core.domain.entities import Commit, Deployment
from autodeploy.deployments.core.domain.enums import DeploymentStatus, Trigger
from autodeploy.deployments.core.domain.exceptions import InvalidTransition, NotRollbackable
from autodeploy.github.core.domain.webhooks import extract
from autodeploy.projects.core.domain.entities import Application, Environment, Project
from autodeploy.projects.core.domain.enums import DeployStrategy
from autodeploy.projects.core.domain.value_objects import AppConfig, Volume
from autodeploy.shared.presentation.http.exceptions import _check_complete


def deployment() -> Deployment:
    environment = Environment.create(project=Project.create(name="shop", description=""), name="production")
    application = Application.create(environment=environment, name="web", config=AppConfig(image="nginx"))
    return Deployment.create(
        application=application, trigger=Trigger.MANUAL, created_by="me", variables="", commit=Commit()
    )


def test_config_round_trip_and_defaults() -> None:
    config = AppConfig(
        image="nginx",
        watch_paths=("a/**",),
        volumes=(Volume("data", "/data"),),
        strategy=DeployStrategy.RECREATE,
    )
    assert AppConfig.from_dict(config.to_dict()) == config
    # A snapshot of an older version, with a field that no longer exists.
    assert AppConfig.from_dict({"image": "nginx", "gone": 1}) == AppConfig(image="nginx")


def test_deployment_states() -> None:
    item = deployment()
    with pytest.raises(InvalidTransition):
        item.move_to(DeploymentStatus.ACTIVE)
    for status in (DeploymentStatus.DEPLOYING, DeploymentStatus.HEALTH_CHECK, DeploymentStatus.ACTIVE):
        item.move_to(status)
    assert item.finished_at
    item.image = "nginx@sha256:1"
    with pytest.raises(NotRollbackable):  # it is live
        item.roll_back("me")
    item.move_to(DeploymentStatus.SUPERSEDED)
    back = item.roll_back("me")
    assert (back.rollback_of, back.image, back.status) == (item.id, item.image, DeploymentStatus.QUEUED)


def test_webhooks_nobody_waits_for() -> None:
    assert extract("star", {}) is None
    deleted_fork = {"head": {"repo": None}}
    pull = {"action": "opened", "pull_request": deleted_fork, "repository": {"full_name": "acme/shop"}}
    assert extract("pull_request", pull) is None


def test_every_error_needs_a_status() -> None:
    with pytest.raises(RuntimeError, match="Unmapped error codes"):
        _check_complete({})
