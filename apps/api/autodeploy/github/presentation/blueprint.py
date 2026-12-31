"""The format of autodeploy.yaml (docs/autodeploy-yaml.md). Settings are named as in the API."""

from typing import Annotated, Any, Self
from uuid import UUID

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from autodeploy.github.core.application.commands import (
    BlueprintApplication,
    BlueprintContent,
    ServiceUse,
)
from autodeploy.github.core.application.exceptions import InvalidBlueprint
from autodeploy.github.core.application.handlers.blueprints import FILE
from autodeploy.github.core.application.queries import EnvironmentContentDTO
from autodeploy.observability.core.application.commands import CreateDashboardCommand, SaveAlertRuleCommand
from autodeploy.observability.core.domain.alerts import RuleContent as DomainRuleContent
from autodeploy.observability.presentation.exchange import ensure_small
from autodeploy.observability.presentation.schemas import DashboardContent, RuleContent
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
_Title = Annotated[str, Field(min_length=1, max_length=100)]


class RepositoryRef(BaseModel):
    installation_id: int | None = Field(
        default=None,
        description="From the list of repositories. Null: any public repository, not deployed on push",
    )
    repository: Repository
    branch: GitRef = Field(description="Where to read the file", examples=["main"])


class ServiceLink(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name = Field(description="A name under `services`", examples=["db"])
    variable: VariableName | None = Field(
        default=None,
        description="Where its address goes. Null: the usual name for its kind",
        examples=["DATABASE_URL"],
    )
    scheme: str | None = Field(
        default=None,
        description="Start of the address. Null: the usual one for its kind",
        examples=["postgresql+asyncpg"],
    )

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
        if not self.image and ref.installation_id is None:
            source = {
                "source": "git",
                "git_url": f"https://github.com/{ref.repository}.git",
                "branch": ref.branch,
            }
        elif not self.image:
            source = {
                "source": "github",
                "installation_id": ref.installation_id,
                "repository": ref.repository,
                "branch": ref.branch,
            }
        return DomainAppConfig.from_dict({**self.model_dump(), **source})


class BlueprintDashboard(DashboardContent):
    description: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def _own_variables(self) -> Self:
        if any(variable.name == "project" for variable in self.variables):
            raise ValueError("a variable cannot be named project: $project is the name of the project")
        return self


class BlueprintRule(RuleContent):
    enabled: bool = True


class Blueprint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    services: dict[Name, ResourceKind] = Field(default={}, max_length=20)
    applications: dict[AppName, BlueprintApp] = Field(min_length=1, max_length=20)
    dashboards: dict[_Title, BlueprintDashboard] = Field(default={}, max_length=10)
    alerts: dict[_Title, BlueprintRule] = Field(default={}, max_length=50)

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
            data = yaml.load(content.decode(), yaml.BaseLoader)  # noqa: S506
            ensure_small(data)
            result = cls.model_validate(data, extra="forbid")  # also in the schemas shared with the API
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
        for name, dashboard in result.dashboards.items():
            try:
                dashboard.to_domain()
            except DomainError as error:
                raise InvalidBlueprint(f"{FILE}: dashboards.{name}: {error}") from None
        return result

    def missing_secrets(self, stored: EnvironmentContentDTO | None = None) -> list[str]:
        """Each name once: applications that share one get the same value."""
        applications = stored.applications if stored else {}
        return list(
            dict.fromkeys(
                secret
                for name, item in self.applications.items()
                for secret in item.secrets
                if secret not in applications.get(name, ())
            )
        )


class BlueprintIn(RepositoryRef):
    """The file is read again, from here."""

    secrets: dict[VariableName, _Value] = Field(
        default={},
        repr=False,
        description="Values for the names that the file lists as secrets. Write-only",
        examples=[{"API_KEY": "value"}],
    )

    def to_content(
        self, blueprint: Blueprint, stored: EnvironmentContentDTO | None = None, *, is_admin: bool
    ) -> BlueprintContent:
        """Queries of dashboards and rules can read the logs of every project, so only administrators
        save them. For others these parts of the file are left out."""
        if missing := [name for name in blueprint.missing_secrets(stored) if not self.secrets.get(name)]:
            raise InvalidBlueprint(f"Enter a value for {', '.join(missing)}")
        return BlueprintContent(
            services=blueprint.services,
            applications=[self._application(name, item) for name, item in blueprint.applications.items()],
            dashboards=[
                CreateDashboardCommand(name=name, description=item.description, content=item.to_domain())
                for name, item in blueprint.dashboards.items()
                if is_admin
            ],
            rules=[
                SaveAlertRuleCommand(
                    rule_id=None,
                    name=name,
                    enabled=rule.enabled,
                    content=DomainRuleContent.from_dict(rule.model_dump(exclude={"enabled"})),
                )
                for name, rule in blueprint.alerts.items()
                if is_admin
            ],
        )

    def _application(self, name: str, item: BlueprintApp) -> BlueprintApplication:
        plain = [
            VariableInput(name=key, value=value, is_secret=False, is_build=False)
            for key, value in item.variables.items()
        ]
        secret = [
            # None keeps the stored value.
            VariableInput(name=key, value=self.secrets.get(key) or None, is_secret=True, is_build=False)
            for key in dict.fromkeys(item.secrets)
        ]
        return BlueprintApplication(
            name=name,
            config=item.to_config(self),
            services=[ServiceUse(use.name, use.variable, use.scheme) for use in item.services],
            variables=plain + secret,
            domains=item.domains,
        )


class ProjectFromBlueprint(BlueprintIn):
    name: str = Field(min_length=1, max_length=64)
    description: str = Field(default="", max_length=500)


class CreatedProject(Response):
    id: UUID


class BlueprintAppOut(Response):
    name: str
    image: str | None = Field(description="Null: built from the repository")
    port: int | None
    services: list[str] = Field(description="Names of the resources that it uses")
    domains: list[str]


class BlueprintOut(Response):
    """What the file would create, to look at before creating it."""

    services: dict[str, ResourceKind] = Field(
        description="Databases, caches and queues: the kind by name", examples=[{"db": "postgres"}]
    )
    applications: list[BlueprintAppOut]
    dashboards: list[str]
    alerts: list[str]
    secrets: list[str] = Field(description="Names that need a value")
    unmentioned: list[str] = Field(
        description="Exists in the environment, but not in the file. Stays as it is"
    )

    @classmethod
    def from_blueprint(cls, blueprint: Blueprint, stored: EnvironmentContentDTO | None = None) -> Self:
        unmentioned = (
            [name for name in stored.services if name not in blueprint.services]
            + [name for name in stored.applications if name not in blueprint.applications]
            if stored
            else []
        )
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
            dashboards=list(blueprint.dashboards),
            alerts=list(blueprint.alerts),
            secrets=blueprint.missing_secrets(stored),
            unmentioned=unmentioned,
        )
