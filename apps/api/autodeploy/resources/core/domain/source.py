"""The address of a database on another server."""

from urllib.parse import urlsplit

from autodeploy.resources.core.domain.enums import ResourceKind
from autodeploy.shared.core.domain.exceptions import ValidationError

_SCHEMES = {
    ResourceKind.POSTGRES: {"postgres", "postgresql"},
    ResourceKind.MYSQL: {"mysql", "mysql2", "mariadb"},
    ResourceKind.MONGODB: {"mongodb", "mongodb+srv"},
}


def source_url(kind: ResourceKind, url: str) -> str:
    """Checked, and without the driver of SQLAlchemy in it."""
    if kind not in _SCHEMES:
        raise ValidationError("Only databases can be copied")
    scheme, separator, rest = url.strip().partition("://")
    if not scheme.endswith("+srv"):
        scheme = scheme.partition("+")[0]
    if not separator or scheme not in _SCHEMES[kind]:
        raise ValidationError(f"The address must start with {' or '.join(sorted(_SCHEMES[kind]))}://")
    url = f"{scheme}://{rest}"
    try:
        parts = urlsplit(url)
        if kind is not ResourceKind.MONGODB:  # its addresses may name several servers
            _ = parts.port
    except ValueError as error:
        raise ValidationError(f"This is not an address: {error}") from None
    if not parts.hostname or not parts.path.strip("/"):
        raise ValidationError("The address needs a server and the name of a database: ...@server/name")
    return url
