from typing import Protocol

from autodeploy.shared.core.domain.settings import SettingsDocument


class ISettingsStore(Protocol):
    """`key` overrides the document's own, for documents that exist more than once."""

    async def get[D: SettingsDocument](self, document: type[D], key: str | None = None) -> D | None: ...
    async def put(self, document: SettingsDocument, key: str | None = None) -> None: ...
    async def delete(self, document: type[SettingsDocument]) -> None: ...
