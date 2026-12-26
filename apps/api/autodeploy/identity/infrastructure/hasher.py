import asyncio
import secrets
from functools import lru_cache

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from autodeploy.identity.core.application.ports import IHasher
from autodeploy.identity.core.domain.value_objects import HashedPassword


class Argon2Hasher(IHasher):
    """Argon2 is slow on purpose, so it runs in a thread. Build once per process."""

    def __init__(self) -> None:
        self._hasher = PasswordHasher()
        self._dummy = self._hasher.hash(secrets.token_hex())

    async def hash(self, plain: str) -> HashedPassword:
        return HashedPassword(await asyncio.to_thread(self._hasher.hash, plain))

    async def verify(self, plain: str, hashed: HashedPassword | None) -> bool:
        try:
            await asyncio.to_thread(self._hasher.verify, hashed.value if hashed else self._dummy, plain)
        except VerifyMismatchError:
            return False
        return hashed is not None


@lru_cache
def get_hasher() -> Argon2Hasher:
    return Argon2Hasher()
