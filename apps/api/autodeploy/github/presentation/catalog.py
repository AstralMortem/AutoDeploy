"""Applications to install with one click. Each is a small autodeploy.yaml (catalog.yaml)."""

import json
import re
import secrets
from functools import cache
from pathlib import Path
from typing import Any
from uuid import UUID

import yaml
from pydantic import BaseModel, Field

from autodeploy.github.core.application.commands import BlueprintContent
from autodeploy.github.core.application.exceptions import CatalogEntryNotFound
from autodeploy.github.presentation.blueprint import Blueprint, BlueprintIn
from autodeploy.projects.presentation.schemas import AppName
from autodeploy.resources.core.domain.enums import ResourceKind
from autodeploy.shared.presentation.http.schemas import Response

_ABOUT = ("title", "description", "category", "icon", "website", "login")


@cache
def _entries() -> dict[str, dict[str, Any]]:
    text = Path(__file__).with_name("catalog.yaml").read_text()
    result: dict[str, dict[str, Any]] = yaml.load(text, yaml.BaseLoader)  # noqa: S506  # as in Blueprint
    return result


def _entry(id: str, name: str) -> dict[str, Any]:
    if id not in _entries():
        raise CatalogEntryNotFound("The catalog has no such application")
    filled: dict[str, Any] = json.loads(re.sub(r"\$name\b", name, json.dumps(_entries()[id])))
    return filled


class CatalogEntry(Response):
    id: str
    title: str
    description: str
    category: str
    icon: str = Field(description="Name of the icon in the panel", examples=["i-simple-icons-grafana"])
    website: str
    images: list[str]
    memory_mb: int = Field(description="Memory limit of its containers together, in MB")
    services: list[ResourceKind] = Field(
        description="Shared services that it gets a part of. They have to be installed"
    )


class InstallIn(BaseModel):
    name: AppName = Field(
        description="Of the application. In a new project also of the project", examples=["grafana"]
    )


class Installed(Response):
    """The passwords are shown only now: later they are secrets of the application."""

    project_id: UUID
    login: str = Field(description="How to sign in, in words")
    secrets: dict[str, str] = Field(description="Generated passwords by variable name")


def list_entries() -> list[CatalogEntry]:
    result = []
    for id, about in _entries().items():
        blueprint, _ = _read(id, "app")
        result.append(
            CatalogEntry(
                id=id,
                **{key: about[key] for key in _ABOUT if key != "login"},
                images=[item.image or "" for item in blueprint.applications.values()],
                memory_mb=sum(item.memory_mb for item in blueprint.applications.values()),
                services=list(blueprint.services.values()),
            )
        )
    return result


def _read(id: str, name: str) -> tuple[Blueprint, str]:
    entry = _entry(id, name)
    data = {key: value for key, value in entry.items() if key not in _ABOUT}
    return Blueprint.model_validate(data, extra="forbid"), entry["login"]


def prepare(id: str, name: str) -> tuple[BlueprintContent, dict[str, str], str]:
    """What to create, its passwords, and how to log in."""
    blueprint, login = _read(id, name)
    passwords = {name: secrets.token_hex(16) for name in blueprint.missing_secrets()}
    # The repository is not used: every entry has an image.
    source = BlueprintIn(installation_id=0, repository="catalog/catalog", branch="main", secrets=passwords)
    return source.to_content(blueprint, is_admin=False), passwords, login
