from enum import StrEnum

from autodeploy.networking.core.application.exceptions import NetworkingErrorCode

ERROR_STATUS: dict[StrEnum, int] = {
    NetworkingErrorCode.DOMAIN_NOT_FOUND: 404,
    NetworkingErrorCode.DOMAIN_TAKEN: 409,
    NetworkingErrorCode.NO_PORT: 400,
    NetworkingErrorCode.NO_APPS_DOMAIN: 409,
    NetworkingErrorCode.DNS_FAILED: 502,
    NetworkingErrorCode.DNS_RECORD_EXISTS: 409,
}
