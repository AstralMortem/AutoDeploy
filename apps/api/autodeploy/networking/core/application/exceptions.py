from enum import StrEnum, auto

from autodeploy.shared.core.application.exceptions import ApplicationError, Conflict, NotFound, UpstreamFailed


class NetworkingErrorCode(StrEnum):
    DOMAIN_NOT_FOUND = auto()
    DOMAIN_TAKEN = auto()
    NO_PORT = auto()
    NO_APPS_DOMAIN = auto()
    DNS_FAILED = auto()
    DNS_RECORD_EXISTS = auto()


class DomainNotFound(NotFound):
    code: StrEnum = NetworkingErrorCode.DOMAIN_NOT_FOUND


class DomainTaken(Conflict):
    code: StrEnum = NetworkingErrorCode.DOMAIN_TAKEN


class NoPort(ApplicationError):
    code: StrEnum = NetworkingErrorCode.NO_PORT


class NoAppsDomain(Conflict):
    code: StrEnum = NetworkingErrorCode.NO_APPS_DOMAIN


class DnsFailed(UpstreamFailed):
    code: StrEnum = NetworkingErrorCode.DNS_FAILED


class DnsRecordExists(Conflict):
    code: StrEnum = NetworkingErrorCode.DNS_RECORD_EXISTS
