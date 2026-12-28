from enum import StrEnum


class ResourceKind(StrEnum):
    POSTGRES = "postgres"
    REDIS = "redis"
    RABBITMQ = "rabbitmq"
    MYSQL = "mysql"
    MONGODB = "mongodb"

    @property
    def dump_suffix(self) -> str | None:
        """Of its files in a backup. None: its content is not part of backups."""
        return {"postgres": ".dump", "mysql": ".sql.gz", "mongodb": ".archive.gz"}.get(self.value)


class ResourceStatus(StrEnum):
    PROVISIONING = "provisioning"
    READY = "ready"
    FAILED = "failed"
    DELETING = "deleting"
