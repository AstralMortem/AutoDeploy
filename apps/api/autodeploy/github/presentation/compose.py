"""docker-compose.yml to autodeploy.yaml, and an environment to both. Text only: nothing is saved here.

Values that look secret never get into a file, only their names.
"""

import math
import posixpath
import re
import shlex
from collections.abc import Callable, Iterator
from typing import Any

from pydantic import Field

from autodeploy.github.core.application.exceptions import InvalidBlueprint
from autodeploy.github.core.application.queries import ExportedApplication, ExportedEnvironmentDTO
from autodeploy.github.presentation.blueprint import _SOURCE, Blueprint, BlueprintApp, RepositoryRef
from autodeploy.observability.presentation.exchange import (
    dashboard_in,
    monitoring_dict,
    read,
    rule_in,
    to_yaml,
)
from autodeploy.observability.presentation.grafana import mapping, number, text
from autodeploy.projects.presentation.schemas import RESERVED
from autodeploy.resources.core.application.ports import Providers
from autodeploy.resources.core.domain.enums import ResourceKind
from autodeploy.shared.presentation.http.schemas import Response

type Note = Callable[[str], None]

_SERVICES = {
    ResourceKind.POSTGRES: {"postgres", "postgresql", "postgis", "timescaledb", "timescaledb-ha", "pgvector"},
    ResourceKind.REDIS: {"redis", "valkey", "redis-stack", "redis-stack-server", "keydb", "dragonfly"},
    ResourceKind.RABBITMQ: {"rabbitmq"},
    ResourceKind.MYSQL: {"mysql", "mysql-server", "mariadb", "percona-server"},
    ResourceKind.MONGODB: {"mongo", "mongodb", "mongodb-community-server", "percona-server-mongodb"},
}
_PROXIES = {"traefik", "nginx-proxy", "acme-companion", "nginx-proxy-manager"}
_SECRET = re.compile(r"PASS|SECRET|TOKEN|PRIVATE|CREDENTIAL|DSN|(^|_)(API_?)?KEYS?($|_)", re.IGNORECASE)
_WITH_PASSWORD = re.compile(r"://[^/@\s]*:[^/@\s]+@")
_URL = re.compile(r"([a-z][a-z0-9+]*)://(?:[^@/]*@)?([\w.-]+)(?::\d+)?(?:/.*)?", re.DOTALL)
_REFERENCE = re.compile(r"\$\$|\$\{(\w+)(?:(:?[-?+])([^}]*))?\}|\$(\w+)")
_NO_EQUIVALENT = (
    "cap_add",
    "configs",
    "devices",
    "entrypoint",
    "extends",
    "extra_hosts",
    "network_mode",
    "pid",
    "privileged",
    "secrets",
    "sysctls",
    "user",
    "working_dir",
)


class ComposeImport(Response):
    yaml: str = Field(description="The autodeploy.yaml")
    notes: list[str] = Field(description="What could not be translated, or has to be checked")


def import_compose(content: str, providers: Providers) -> ComposeImport:
    data = mapping(read(content))
    found = {str(name): mapping(service) for name, service in mapping(data.get("services")).items()}
    if not found:
        raise InvalidBlueprint("This is not a docker-compose.yml: it has no services")
    notes: dict[str, None] = {}  # each once, in order
    if data.get("include"):
        notes["Files under include are not read. Convert them on their own"] = None
    result = _Conversion(found, providers, notes.setdefault).run()
    if not result["applications"]:
        raise InvalidBlueprint("There is no application in this file, only databases or proxies")
    yaml = to_yaml({name: part for name, part in result.items() if part})
    try:
        Blueprint.parse(
            yaml.encode(), RepositoryRef(installation_id=1, repository="owner/name", branch="main")
        )
    except InvalidBlueprint as error:
        notes[f"Correct this in the result: {error}"] = None
    return ComposeImport(yaml=yaml, notes=list(notes))


def _own_name(name: str, longest: int = 40) -> str:
    result = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    result = result if result[:1].isalpha() else f"app-{result}"
    return result[:longest].strip("-")


def _pairs(value: Any) -> Iterator[tuple[str, Any]]:
    """Compose writes environment and labels as a mapping or as a list of NAME=value."""
    if isinstance(value, dict):
        yield from ((str(name), item) for name, item in value.items())
    elif isinstance(value, list):
        for item in value:
            name, is_set, rest = text(item).partition("=")
            yield name, rest if is_set else None


def _resolve(value: str) -> str | None:
    """With the defaults of ${NAME:-default}. None: a part of it is not in the file."""
    is_known = True

    def replace(match: re.Match[str]) -> str:
        nonlocal is_known
        if match[0] == "$$":
            return "$"
        if match[2] in (":-", "-"):
            return match[3]
        is_known = False
        return ""

    result = _REFERENCE.sub(replace, value)
    return result if is_known else None


class _Conversion:
    def __init__(self, found: dict[str, dict[str, Any]], providers: Providers, note: Note) -> None:
        self._found = found
        self._providers = providers
        self._note = note
        self._services: dict[str, tuple[str, ResourceKind]] = {}  # by the name in the file
        self._names: dict[str, str] = {}

    def run(self) -> dict[str, dict[str, Any]]:
        applications = {}
        for name, service in self._found.items():
            image = text(service.get("image")).split("@")[0].split("/")[-1].split(":")[0]
            kind = next((kind for kind, images in _SERVICES.items() if image in images), None)
            if kind and not service.get("build"):
                self._services[name] = (_own_name(name), kind)
                self._note(f"{name}: its data is not copied. The new {kind} starts empty")
            elif image in _PROXIES:
                self._note(f"{name}: left out, AutoDeploy has its own proxy with HTTPS")
            else:
                own = _own_name(name)
                self._names[name] = own = f"{own}-app" if own in RESERVED else own
                if own != name:
                    self._note(f"{name}: is called {own} here, also as a host name for other applications")
        for name, own in self._names.items():
            if application := self._application(name, self._found[name]):
                applications[own] = application
        if any(kind is ResourceKind.REDIS for _, kind in self._services.values()):
            self._note(
                "Redis is shared: applications may only use keys that start with REDIS_KEY_PREFIX. "
                "See docs/databases.md for Celery"
            )
        services = {own: kind.value for own, kind in self._services.values()}
        return {"services": services, "applications": applications}

    def _application(self, name: str, service: dict[str, Any]) -> dict[str, Any] | None:
        def note(message: str) -> None:
            self._note(f"{name}: {message}")

        result: dict[str, Any] = {}
        if service.get("build"):
            result |= self._build(service["build"], note)
        elif image := _resolve(text(service.get("image"))):
            result["image"] = image
        else:
            note("left out, it has neither an image nor a build")
            return None
        labels = dict(_pairs(service.get("labels")))
        port = self._port(service, labels, note)
        if port:
            result["port"] = port
            if path := self._health(service):
                result["health_path"] = path
        command = service.get("command")
        command = shlex.join(map(text, command)) if isinstance(command, list) else text(command)
        if command:
            result["start_command"] = command.replace("$$", "$")
        result |= self._limits(service)
        if volumes := self._volumes(service, note):
            result |= {"volumes": volumes, "strategy": "recreate"}
        result |= self._environment(service, note)
        rules = " ".join(text(value) for label, value in labels.items() if label.endswith(".rule"))
        hosts = [
            host for part in re.findall(r"Host\(([^)]*)\)", rules) for host in re.findall(r"`([^`]+)`", part)
        ]
        if port and (
            domains := list(dict.fromkeys(host for host in hosts if "." in host and "$" not in host))
        ):
            result["domains"] = domains
        if service.get("env_file"):
            note("env_file is not read. Add its variables, and list the secret ones under secrets")
        if unknown := [key for key in _NO_EQUIVALENT if service.get(key)]:
            note(f"{', '.join(unknown)} cannot be set here")
        if (number(mapping(service.get("deploy")).get("replicas")) or 1) > 1:
            note("runs once, there are no replicas")
        return result

    def _build(self, build: Any, note: Note) -> dict[str, Any]:
        settings = mapping(build) or {"context": build}
        context = posixpath.normpath(text(settings.get("context")) or ".")
        if context.startswith(("/", "..")) or "://" in text(settings.get("context")):
            note(f"its build context {context} is outside of the repository")
            context = "."
        result = {}
        if context != ".":
            result["build_context"] = context
        if (dockerfile := text(settings.get("dockerfile"))) and dockerfile != "Dockerfile":
            result["dockerfile_path"] = posixpath.normpath(dockerfile)
        if args := [arg for arg, _ in _pairs(settings.get("args"))]:
            note(f"add {', '.join(args)} in the panel as build variables")
        if settings.get("target"):
            note("a build target cannot be chosen, the last stage of the Dockerfile is used")
        return result

    def _port(self, service: dict[str, Any], labels: dict[str, Any], note: Note) -> int | None:
        found = [value for label, value in labels.items() if label.endswith(".loadbalancer.server.port")]
        for entry in service.get("ports") or [] if isinstance(service.get("ports"), list) else []:
            port, _, protocol = text(mapping(entry).get("target") or entry).partition("/")
            if protocol != "udp":
                found.append(port.split(":")[-1])
        if not found and isinstance(service.get("expose"), list):
            found = [text(port).partition("/")[0] for port in service["expose"]]
        ports = list(dict.fromkeys(int(port) for port in map(text, found) if port.isdecimal()))
        if len(ports) > 1:
            note(f"only port {ports[0]} is reachable from outside, not {', '.join(map(str, ports[1:]))}")
        elif found and not ports:
            note(f"its port {text(found[0])} is not a single number. Set it by hand")
        return ports[0] if ports else None

    def _health(self, service: dict[str, Any]) -> str | None:
        test = mapping(service.get("healthcheck")).get("test")
        command = " ".join(map(text, test)) if isinstance(test, list) else text(test)
        match = re.search(
            r"https?://(?:localhost|127\.0\.0\.1|0\.0\.0\.0)(?::[^/\s]+)?(/[^\s\"'|);]*)", command
        )
        return match[1] if match else None

    def _limits(self, service: dict[str, Any]) -> dict[str, Any]:
        limits = mapping(mapping(mapping(service.get("deploy")).get("resources")).get("limits"))
        result: dict[str, Any] = {}
        memory = _resolve(text(service.get("mem_limit") or limits.get("memory"))) or ""
        if match := re.fullmatch(r"([\d.]+)\s*([bkmg]?)b?", memory.lower()):
            sizes = {"": 1, "b": 1, "k": 1024, "m": 1024**2, "g": 1024**3}
            result["memory_mb"] = max(16, math.ceil((number(match[1]) or 0) * sizes[match[2]] / 1024**2))
        if cpus := number(_resolve(text(service.get("cpus") or limits.get("cpus")))):
            result["cpus"] = max(0.1, cpus)
        return result

    def _volumes(self, service: dict[str, Any], note: Note) -> list[dict[str, str]]:
        result = []
        for entry in service.get("volumes") or [] if isinstance(service.get("volumes"), list) else []:
            if isinstance(entry, dict):
                source, path = text(entry.get("source")), text(entry.get("target"))
            else:
                source, _, path = text(entry).partition(":")
                path = path.partition(":")[0]
            if not path:
                source, path = "", source
            if "docker.sock" in source:
                note("cannot get access to Docker")
            elif source.startswith((".", "/", "~", "$")):
                note(f"{source} is on the old server. Put {path} into the image, or add a volume and copy it")
            elif path:
                result.append({"name": _own_name(source or path), "path": path})
        if result:
            note("the content of its volumes is not copied")
        return result

    def _environment(self, service: dict[str, Any], note: Note) -> dict[str, Any]:
        links: dict[str, dict[str, str]] = {}  # by variable
        variables: dict[str, str] = {}
        secrets: list[str] = []
        hosts: list[tuple[str, str]] = []
        for name, raw in _pairs(service.get("environment")):
            # YAML turns true and 1.0 into values of its own.
            value = str(raw).lower() if isinstance(raw, bool) else text(raw)
            url = _URL.fullmatch(value)
            if url and url[2] in self._services:
                links[name] = self._link(url[2], name, url[1], note)
            elif value in self._services:
                hosts.append((name, value))
            elif (resolved := _resolve(value)) is None or raw is None:
                secrets.append(name)
            elif (_SECRET.search(name) or _WITH_PASSWORD.search(resolved)) and resolved:
                secrets.append(name)
                note(f"the value of {name} looks secret, so it is not in the result. You are asked for it")
            else:
                variables[name] = resolved
        linked = {link["name"] for link in links.values()}
        for name, service_name in hosts:
            variable = self._providers[self._services[service_name][1]].variable
            note(f"{name} is the host of {service_name}. Read the whole address from {variable} instead")
        needed = service.get("depends_on")
        needed = [*(needed if isinstance(needed, list | dict) else []), *(item for _, item in hosts)]
        for service_name in dict.fromkeys(map(text, needed)):
            if service_name in self._services and self._services[service_name][0] not in linked:
                variable = self._providers[self._services[service_name][1]].variable
                if variable not in links:
                    links[variable] = {"name": self._services[service_name][0]}
        result: dict[str, Any] = {}
        if links:
            result["services"] = [link["name"] if len(link) == 1 else link for link in links.values()]
        # A linked service decides these.
        variables = {name: value for name, value in variables.items() if name not in links}
        if variables:
            result["variables"] = variables
        if secrets := [name for name in dict.fromkeys(secrets) if name not in links]:
            result["secrets"] = secrets
        return result

    def _link(self, service: str, variable: str, scheme: str, note: Note) -> dict[str, str]:
        name, kind = self._services[service]
        provider = self._providers[kind]
        result = {"name": name}
        if variable != provider.variable:
            result["variable"] = variable
        if scheme not in provider.schemes:
            note(f"{variable} starts with {provider.schemes[0]}:// instead of {scheme}://")
        elif scheme != provider.schemes[0]:
            result["scheme"] = scheme
        return result


# --- out ---


def _comments(content: ExportedEnvironmentDTO) -> list[str]:
    result = [
        f"{content.project}, {content.environment}. Exported by AutoDeploy, without the values of secrets."
    ]
    repositories = {}
    for item in content.applications:
        if repository := item.config["repository"] or item.config["git_url"]:
            repositories[item.name] = f"{repository} ({item.config['branch']})"
    if len(set(repositories.values())) > 1:
        result.append(
            "The applications are built from different repositories, but a file describes only its own:"
        )
    result += [f"  {name}: {repository}" for name, repository in repositories.items()]
    return result


def export_blueprint(content: ExportedEnvironmentDTO, providers: Providers) -> str:
    comments = _comments(content)
    applications = {}
    for item in content.applications:
        config = {name: value for name, value in item.config.items() if name not in _SOURCE}
        if config["build_strategy"] == "static" and not config["image"]:
            del config["port"]  # always the same
        services: list[Any] = []
        for link in item.services:
            provider = providers[content.services[link.service]]
            long = {
                **({"variable": link.variable} if link.variable != provider.variable else {}),
                **({"scheme": link.scheme} if link.scheme != provider.schemes[0] else {}),
            }
            services.append({"name": link.service, **long} if long else link.service)
        # The model leaves out defaults, except in links, which have a short form.
        settings = BlueprintApp.model_validate(config).model_dump(mode="json", exclude_defaults=True)
        applications[item.name] = {
            **settings,
            **({"services": services} if services else {}),
            **({"variables": item.variables} if item.variables else {}),
            **({"secrets": item.secrets} if item.secrets else {}),
            **({"domains": item.domains} if item.domains else {}),
        }
        if item.build_variables:
            comments.append(f"{item.name}: mark as build variables again: {', '.join(item.build_variables)}")
    monitoring = monitoring_dict(
        [dashboard_in(item) for item in content.dashboards], [rule_in(item) for item in content.rules]
    )
    services_part = {name: kind.value for name, kind in content.services.items()}
    parts = {"services": services_part, "applications": applications, **monitoring}
    return to_yaml({name: part for name, part in parts.items() if part}, comments)


def _escape(value: str) -> str:
    return value.replace("$", "$$")


def _compose_service(name: str, kind: ResourceKind) -> tuple[dict[str, Any], str]:
    """The container, and its address after the scheme."""
    password = f"{re.sub('[^A-Z0-9]', '_', name.upper())}_PASSWORD"
    login = f"app:${{{password}:?}}@{name}"
    match kind:
        case ResourceKind.POSTGRES:
            settings = {
                "POSTGRES_USER": "app",
                "POSTGRES_PASSWORD": f"${{{password}:?}}",
                "POSTGRES_DB": "app",
            }
            volume, image = "/var/lib/postgresql", "postgres:18-alpine"
            address = f"{login}:5432/app"
        case ResourceKind.REDIS:
            settings, volume, image = {}, "/data", "redis:8-alpine"
            address = f"{name}:6379/0"
        case ResourceKind.RABBITMQ:
            prefix = "RABBITMQ_DEFAULT"
            settings = {
                f"{prefix}_USER": "app",
                f"{prefix}_PASS": f"${{{password}:?}}",
                f"{prefix}_VHOST": "app",
            }
            volume, image = "/var/lib/rabbitmq", "rabbitmq:4-management-alpine"
            address = f"{login}:5672/app"
        case ResourceKind.MYSQL:
            settings = {
                "MYSQL_USER": "app",
                "MYSQL_PASSWORD": f"${{{password}:?}}",
                "MYSQL_DATABASE": "app",
                "MYSQL_RANDOM_ROOT_PASSWORD": "yes",
            }
            volume, image = "/var/lib/mysql", "mysql:8.4"
            address = f"{login}:3306/app"
        case ResourceKind.MONGODB:
            settings = {
                "MONGO_INITDB_ROOT_USERNAME": "app",
                "MONGO_INITDB_ROOT_PASSWORD": f"${{{password}:?}}",
            }
            volume, image = "/data/db", "mongo:8"
            address = f"{login}:27017/app?authSource=admin"
    container = {
        "image": image,
        **({"environment": settings} if settings else {}),
        "volumes": [f"{name}:{volume}"],
        "restart": "unless-stopped",
    }
    return container, address


def export_compose(content: ExportedEnvironmentDTO) -> str:
    comments = [
        *_comments(content),
        "Put the values of secrets and passwords into a file named .env next to it.",
    ]
    services: dict[str, Any] = {}
    volumes: dict[str, None] = {}
    addresses = {}
    for name, kind in content.services.items():
        services[name], addresses[name] = _compose_service(name, kind)
        volumes[name] = None
    for item in content.applications:
        config, environment = item.config, _compose_environment(item, addresses)
        services[item.name] = {
            **_compose_source(item, comments),
            **({"command": _escape(config["start_command"])} if config["start_command"] else {}),
            **({"environment": environment} if environment else {}),
            **({"ports": [str(config["port"])]} if config["port"] else {}),
            **(
                {
                    "volumes": [
                        f"{item.name}-{volume['name']}:{volume['path']}" for volume in config["volumes"]
                    ]
                }
                if config["volumes"]
                else {}
            ),
            **(
                {"depends_on": list(dict.fromkeys(link.service for link in item.services))}
                if item.services
                else {}
            ),
            "mem_limit": f"{config['memory_mb']}m",
            "cpus": config["cpus"],
            "restart": "unless-stopped",
        }
        volumes |= dict.fromkeys(f"{item.name}-{volume['name']}" for volume in config["volumes"])
        for job in config["jobs"]:
            when = " ".join((job["schedule"] or "by hand").split())
            comments.append(f"{item.name}: run {job['command']!r} yourself ({when})")
        if item.domains:
            comments.append(f"{item.name}: needs a proxy for {', '.join(item.domains)}")
    # YAML writes an empty volume as null, which is what Compose expects.
    return to_yaml({"services": services, **({"volumes": volumes} if volumes else {})}, comments)


def _compose_environment(item: ExportedApplication, addresses: dict[str, str]) -> dict[str, str]:
    result = {name: _escape(value) for name, value in item.variables.items()}
    result |= {name: f"${{{name}:?}}" for name in item.secrets}
    for link in item.services:
        result[link.variable] = f"{link.scheme}://{addresses[link.service]}"
        if link.scheme == "redis":
            result[f"{link.variable.removesuffix('_URL')}_KEY_PREFIX"] = f"{link.service}:"
    return result


def _compose_source(item: ExportedApplication, comments: list[str]) -> dict[str, Any]:
    config = item.config
    if config["source"] == "image":
        return {"image": config["image"]}
    if config["build_strategy"] == "static":
        comments.append(f"{item.name}: is a static site without a Dockerfile. Write one for it")
    return {"build": {"context": config["build_context"], "dockerfile": config["dockerfile_path"]}}
