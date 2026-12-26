from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    """Process configuration. Everything an administrator edits in the UI lives in the database instead."""

    model_config = SettingsConfigDict(env_file=None)

    database_url: str
    # Comma-separated Fernet keys: the first encrypts, all of them decrypt.
    secret_key: str
    # One-time token that authorises creating the first administrator.
    setup_token: str = ""
    web_dir: Path = Path("/app/web")
    traefik_dir: Path = Path("/etc/traefik/dynamic")
    github_api_url: str = "https://api.github.com"
    # Administrator access to the shared services; only the worker has these.
    postgres_admin_url: str = ""
    redis_admin_url: str = ""
    rabbitmq_admin_url: str = ""
    docker_socket: str = "/var/run/docker.sock"
    # Name of the worker's own container; empty when it runs directly on the host (tests, development).
    worker_container: str = ""
    log_level: str = "INFO"


@lru_cache
def get_config() -> Config:
    return Config()
