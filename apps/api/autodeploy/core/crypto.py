import json
from typing import Any

from cryptography.fernet import Fernet, MultiFernet

from autodeploy.core.config import get_config


def _fernet() -> MultiFernet:
    return MultiFernet([Fernet(key.strip()) for key in get_config().secret_key.split(",")])


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(token: str) -> str:
    return _fernet().decrypt(token.encode()).decode()


def encrypt_json(value: dict[str, Any]) -> str:
    return encrypt(json.dumps(value))


def decrypt_json(token: str) -> dict[str, Any]:
    result: dict[str, Any] = json.loads(decrypt(token))
    return result
