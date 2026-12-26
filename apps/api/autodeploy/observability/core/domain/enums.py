from enum import StrEnum


class PanelKind(StrEnum):
    LINE = "line"
    STAT = "stat"
    TABLE = "table"
    LOGS = "logs"
    TEXT = "text"


class DataSource(StrEnum):
    PROMETHEUS = "prometheus"
    LOKI = "loki"


class Unit(StrEnum):
    NUMBER = "number"
    PERCENT = "percent"  # 0 to 100
    RATIO = "ratio"  # 0 to 1, shown as a percentage
    BYTES = "bytes"
    BYTES_PER_SECOND = "bytes_per_second"
    SECONDS = "seconds"
    STATE = "state"  # 1 is up, 0 is down


class VariableKind(StrEnum):
    LABEL = "label"  # pick from the values of a label
    TEXT = "text"


class IssueStatus(StrEnum):
    OPEN = "open"
    RESOLVED = "resolved"  # opens again when it happens again
    IGNORED = "ignored"


class IssueLevel(StrEnum):
    FATAL = "fatal"
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"
    DEBUG = "debug"


class Severity(StrEnum):
    WARNING = "warning"
    CRITICAL = "critical"


class RuleStatus(StrEnum):
    OFF = "off"
    UNKNOWN = "unknown"  # not checked yet
    OK = "ok"
    PENDING = "pending"  # over the limit, but not for long enough
    FIRING = "firing"
    FAILED = "failed"  # the query does not work
