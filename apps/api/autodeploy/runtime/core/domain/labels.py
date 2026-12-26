"""How the platform recognises what it created in Docker."""

from autodeploy.projects.core.domain.ids import ApplicationID

MANAGED = "autodeploy.managed"
APP_LABEL = "autodeploy.app_id"


def image_repository(application_id: ApplicationID) -> str:
    return f"autodeploy-app/{application_id.value.hex[-12:]}"
