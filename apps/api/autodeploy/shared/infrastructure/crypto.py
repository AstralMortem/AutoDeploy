import hashlib
import hmac
import json
from functools import lru_cache
from typing import Any

from cryptography.fernet import Fernet, MultiFernet

from autodeploy.shared.core.application.ports.cipher import ICipher
from autodeploy.shared.infrastructure.config import get_config


class FernetCipher(ICipher):
    def __init__(self, keys: str) -> None:
        """Comma-separated keys: the first encrypts, all of them decrypt."""
        self._oldest = keys.split(",")[-1].strip().encode()
        self._fernet = MultiFernet([Fernet(key.strip()) for key in keys.split(",")])

    def encrypt(self, value: str) -> str:
        return self._fernet.encrypt(value.encode()).decode()

    def decrypt(self, token: str) -> str:
        return self._fernet.decrypt(token.encode()).decode()

    def encrypt_json(self, value: dict[str, Any]) -> str:
        return self.encrypt(json.dumps(value))

    def decrypt_json(self, token: str) -> dict[str, Any]:
        result: dict[str, Any] = json.loads(self.decrypt(token))
        return result

    def sign(self, value: str) -> str:
        return hmac.new(self._oldest, value.encode(), hashlib.sha256).hexdigest()


@lru_cache
def get_cipher() -> FernetCipher:
    return FernetCipher(get_config().secret_key.get_secret_value())
