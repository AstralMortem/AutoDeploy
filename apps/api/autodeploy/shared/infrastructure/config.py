from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    """Process configuration. Everything an administrator edits in the UI lives in the database instead."""

    model_config = SettingsConfigDict(env_file=None)

    database_url: str
    # Comma-separated Fernet keys: the first encrypts, all of them decrypt.
    secret_key: SecretStr
    # One-time token that authorises creating the first administrator.
    setup_token: SecretStr = SecretStr("")
    web_dir: Path = Path("/app/web")
    traefik_dir: Path = Path("/etc/traefik/dynamic")
    github_api_url: str = "https://api.github.com"
    # The installation directory on the host, with platform.env and backups. Worker only.
    home_dir: Path = Path("/autodeploy")
    # Administrator access to the shared services; only the worker has these.
    postgres_admin_url: SecretStr = SecretStr("")
    redis_admin_url: SecretStr = SecretStr("")
    rabbitmq_admin_url: SecretStr = SecretStr("")
    # Limits of the shared BuildKit container. Memory and CPU apply when it is created.
    build_concurrency: int = 1
    build_memory_mb: int = 2048
    build_cpus: float = 2
    build_cache: str = "10GB"
    build_timeout_minutes: int = 30
    # The observability stack runs next to the platform (scripts/observability.sh).
    observability: bool = False
    # False: the panel's own dashboards and alerts are enough.
    grafana: bool = True
    # Hostnames; empty: not public.
    grafana_domain: str = ""
    glitchtip_host: str = ""
    docker_socket: str = "/var/run/docker.sock"
    # Name of the worker's own container; empty when it runs directly on the host (tests, development).
    worker_container: str = ""
    log_level: str = "INFO"

    @property
    def grafana_host(self) -> str:
        return self.grafana_domain if self.grafana else ""


@lru_cache
def get_config() -> Config:
    return Config()
