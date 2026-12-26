"""How applications report errors: with any Sentry SDK, to a DSN that leads to AutoDeploy."""

import hmac

from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.shared.core.application.ports.cipher import ICipher

# Traefik is in every environment's network, and passes on nothing but the path for errors.
INTERNAL_HOST = "http://ad-traefik"


def error_key(cipher: ICipher, id: ApplicationID) -> str:
    """Derived, so nothing has to be stored or created.
    shortcut: a leaked key cannot be replaced on its own, store keys when somebody needs that."""
    return cipher.sign(f"errors:{id}")[:32]


def is_error_key(cipher: ICipher, id: ApplicationID, key: str) -> bool:
    return hmac.compare_digest(error_key(cipher, id).encode(), key.encode())


def error_dsn(cipher: ICipher, id: ApplicationID, origin: str = INTERNAL_HOST) -> str:
    """SDKs accept only a number as the project, so the id is written as one."""
    scheme, host = origin.split("://")
    return f"{scheme}://{error_key(cipher, id)}@{host}/{id.value.int}"
