from typing import Annotated

from autodeploy.operations.core.application.handlers.backups import (
    DisconnectRemoteBackupsCommandHandler,
    GetBackupStatusQueryHandler,
    RequestFetchBackupCommandHandler,
    RequestRestoreCommandHandler,
    SaveBackupSettingsCommandHandler,
    SaveRemoteBackupsCommandHandler,
    StartBackupCommandHandler,
)
from autodeploy.operations.core.application.handlers.copies import RequestCopyCommandHandler
from autodeploy.operations.core.application.handlers.history import (
    ListAuditQueryHandler,
    ListEventsQueryHandler,
)
from autodeploy.operations.core.application.handlers.notifications import (
    DeleteChannelCommandHandler,
    GetAlertSettingsQueryHandler,
    SaveAlertPolicyCommandHandler,
    SaveChannelCommandHandler,
    TestChannelCommandHandler,
)
from autodeploy.operations.infrastructure.notifier import HttpNotifier
from autodeploy.operations.infrastructure.remote_backups import open_remote
from autodeploy.shared.infrastructure.crypto import get_cipher
from autodeploy.shared.presentation.http.wiring import provide
from autodeploy.unit_of_work import SAUnitOfWork

ListEvents = Annotated[ListEventsQueryHandler, provide(lambda: ListEventsQueryHandler(SAUnitOfWork()))]
ListAudit = Annotated[ListAuditQueryHandler, provide(lambda: ListAuditQueryHandler(SAUnitOfWork()))]
GetBackupStatus = Annotated[
    GetBackupStatusQueryHandler, provide(lambda: GetBackupStatusQueryHandler(SAUnitOfWork()))
]
SaveBackupSettings = Annotated[
    SaveBackupSettingsCommandHandler, provide(lambda: SaveBackupSettingsCommandHandler(SAUnitOfWork()))
]
StartBackup = Annotated[StartBackupCommandHandler, provide(lambda: StartBackupCommandHandler(SAUnitOfWork()))]
RequestRestore = Annotated[
    RequestRestoreCommandHandler, provide(lambda: RequestRestoreCommandHandler(SAUnitOfWork()))
]
SaveRemoteBackups = Annotated[
    SaveRemoteBackupsCommandHandler,
    provide(lambda: SaveRemoteBackupsCommandHandler(SAUnitOfWork(), open_remote, get_cipher())),
]
DisconnectRemoteBackups = Annotated[
    DisconnectRemoteBackupsCommandHandler,
    provide(lambda: DisconnectRemoteBackupsCommandHandler(SAUnitOfWork())),
]
RequestFetchBackup = Annotated[
    RequestFetchBackupCommandHandler, provide(lambda: RequestFetchBackupCommandHandler(SAUnitOfWork()))
]
GetAlertSettings = Annotated[
    GetAlertSettingsQueryHandler, provide(lambda: GetAlertSettingsQueryHandler(SAUnitOfWork()))
]
SaveAlertPolicy = Annotated[
    SaveAlertPolicyCommandHandler, provide(lambda: SaveAlertPolicyCommandHandler(SAUnitOfWork()))
]
SaveChannel = Annotated[
    SaveChannelCommandHandler, provide(lambda: SaveChannelCommandHandler(SAUnitOfWork(), get_cipher()))
]
DeleteChannel = Annotated[
    DeleteChannelCommandHandler, provide(lambda: DeleteChannelCommandHandler(SAUnitOfWork()))
]
TestChannel = Annotated[
    TestChannelCommandHandler,
    provide(lambda: TestChannelCommandHandler(SAUnitOfWork(), HttpNotifier(), get_cipher())),
]
RequestCopy = Annotated[
    RequestCopyCommandHandler, provide(lambda: RequestCopyCommandHandler(SAUnitOfWork(), get_cipher()))
]
