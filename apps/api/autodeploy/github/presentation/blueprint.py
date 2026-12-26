"""The format of autodeploy.yaml (docs/autodeploy-yaml.md). Settings are named as in the API."""

from typing import Annotated, Any, Self
from uuid import UUID

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from autodeploy.github.core.application.commands import (
    BlueprintApplication,
    CreateFromBlueprintCommand,
    ServiceUse,
)
from autodeploy.github.core.application.exceptions import InvalidBlueprint
from autodeploy.github.core.application.handlers.blueprints import FILE
from autodeploy.projects.core.application.commands import VariableInput
from autodeploy.projects.core.domain.value_objects import STATIC_PORT
from autodeploy.projects.core.domain.value_objects import AppConfig as DomainAppConfig
from autodeploy.projects.presentation.schemas import AppConfig, AppName, explain
from autodeploy.resources.core.domain.enums import ResourceKind
from autodeploy.shared.core.domain.exceptions import DomainError
from autodeploy.shared.presentation.http.schemas import (
    GitRef,
    Hostname,
    Name,
    Repository,
    Response,
    VariableName,
)

MAX_SIZE = 64 * 1024
# Decided by the repository that was picked, or by `image`.
_SOURCE = {"source", "installation_id", "repository", "git_url", "branch"}
_Value = Annotated[str, Field(max_length=65536)]


class RepositoryRef(BaseModel):
    installation_id: int
    repository: Repository
    branch: GitRef


class ServiceLink(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    variable: VariableName | None = None
    scheme: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _short_form(cls, data: Any) -> Any:
        return {"name": data} if isinstance(data, str) else data


class BlueprintApp(AppConfig):
    model_config = ConfigDict(extra="forbid")  # a misspelled setting must not be ignored

    services: list[ServiceLink] = Field(default=[], max_length=20)
    variables: dict[VariableName, _Value] = Field(default={}, max_length=200)
    secrets: list[VariableName] = Field(default=[], max_length=100)  # only names: the values are asked for
    domains: list[Hostname] = Field(default=[], max_length=20)

    @model_validator(mode="before")
    @classmethod
    def _no_source(cls, data: Any) -> Any:
        if isinstance(data, dict) and (names := _SOURCE & data.keys()):
            raise ValueError(f"{', '.join(sorted(names))} cannot be set here")
        return data

    @model_validator(mode="after")
    def _no_doubles(self) -> Self:
        if both := self.variables.keys() & set(self.secrets):
            raise ValueError(f"{', '.join(sorted(both))}: either a variable or a secret")
        return self

    def to_config(self, ref: RepositoryRef) -> DomainAppConfig:
        source: dict[str, Any] = {"source": "image"}
        if not self.image:
            source = {
                "source": "github",
                "installation_id": ref.installation_id,
                "repository": ref.repository,
                "branch": ref.branch,
            }
        return DomainAppConfig.from_dict({**self.model_dump(), **source})


class Blueprint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    services: dict[Name, ResourceKind] = Field(default={}, max_length=20)
    applications: dict[AppName, BlueprintApp] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def _known_services(self) -> Self:
        for name, application in self.applications.items():
            if unknown := {use.name for use in application.services} - self.services.keys():
                raise ValueError(f"{name} uses {', '.join(sorted(unknown))}, which is not under services")
        return self

    @classmethod
    def parse(cls, content: bytes, ref: RepositoryRef) -> Self:
        if len(content) > MAX_SIZE:
            raise InvalidBlueprint(f"{FILE} is larger than {MAX_SIZE // 1024} KB")
        try:
            # BaseLoader keeps every value as it is written (1.10, yes) and builds no objects.
            result = cls.model_validate(yaml.load(content.decode(), yaml.BaseLoader))  # noqa: S506
        except ValidationError as error:
            raise InvalidBlueprint(f"{FILE}: {explain(error)}") from None
        except (yaml.YAMLError, UnicodeDecodeError, RecursionError) as error:
            raise InvalidBlueprint(f"{FILE} is not valid YAML: {error}") from None
        for name, application in result.applications.items():
            try:
                config = application.to_config(ref)
            except DomainError as error:
                raise InvalidBlueprint(f"{FILE}: applications.{name}: {error}") from None
            if application.domains and not config.port:
                raise InvalidBlueprint(f"{FILE}: applications.{name}: domains need a port")
        return result

    @property
    def secrets(self) -> list[str]:
        """Each name once: applications that share one get the same value."""
        return list(dict.fromkeys(name for item in self.applications.values() for name in item.secrets))


class ProjectFromBlueprint(RepositoryRef):
    name: str = Field(min_length=1, max_length=64)
    description: str = Field(default="", max_length=500)
    secrets: dict[VariableName, _Value] = Field(default={}, repr=False)

    def to_dto(self, blueprint: Blueprint, created_by: str) -> CreateFromBlueprintCommand:
        if missing := [name for name in blueprint.secrets if not self.secrets.get(name)]:
            raise InvalidBlueprint(f"Enter a value for {', '.join(missing)}")
        return CreateFromBlueprintCommand(
            name=self.name,
            description=self.description,
            services=blueprint.services,
            applications=[self._application(name, item) for name, item in blueprint.applications.items()],
            created_by=created_by,
        )

    def _application(self, name: str, item: BlueprintApp) -> BlueprintApplication:
        plain = [
            VariableInput(name=key, value=value, is_secret=False, is_build=False)
            for key, value in item.variables.items()
        ]
        secret = [
            VariableInput(name=key, value=self.secrets[key], is_secret=True, is_build=False)
            for key in dict.fromkeys(item.secrets)
        ]
        return BlueprintApplication(
            name=name,
            config=item.to_config(self),
            services=[ServiceUse(use.name, use.variable, use.scheme) for use in item.services],
            variables=plain + secret,
            domains=item.domains,
        )


class CreatedProject(Response):
    id: UUID


class BlueprintAppOut(Response):
    name: str
    image: str | None
    port: int | None
    services: list[str]
    domains: list[str]


class BlueprintOut(Response):
    """What the file would create, to look at before creating it."""

    services: dict[str, ResourceKind]
    applications: list[BlueprintAppOut]
    secrets: list[str]

    @classmethod
    def from_blueprint(cls, blueprint: Blueprint) -> Self:
        return cls(
            services=blueprint.services,
            applications=[
                BlueprintAppOut(
                    name=name,
                    image=item.image,
                    port=STATIC_PORT if item.build_strategy == "static" and not item.image else item.port,
                    services=[use.name for use in item.services],
                    domains=item.domains,
                )
                for name, item in blueprint.applications.items()
            ],
            secrets=blueprint.secrets,
        )
