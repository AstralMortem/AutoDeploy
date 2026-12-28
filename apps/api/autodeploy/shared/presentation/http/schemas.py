import re
from typing import Annotated, Any, Self

from fastapi.responses import PlainTextResponse
from pydantic import AfterValidator, BaseModel, ConfigDict, Field

_HOSTNAME = re.compile(r"(?!.{254})([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]*[a-z0-9]")


class Response(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    @classmethod
    def from_dto(cls, dto: Any) -> Self:
        return cls.model_validate(dto)


def _hostname(value: str) -> str:
    value = value.strip().lower().rstrip(".")
    if not _HOSTNAME.fullmatch(value):
        raise ValueError("must be a hostname such as app.example.com")
    return value


Hostname = Annotated[str, AfterValidator(_hostname)]
# Names double as hostnames and container name parts.
_NAME = "Lowercase letters, digits and dashes, at most 40. Starts with a letter"
Name = Annotated[str, Field(pattern=r"^[a-z]([a-z0-9-]{0,38}[a-z0-9])?$", description=_NAME)]
VariableName = Annotated[str, Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")]
Repository = Annotated[
    str,
    Field(
        pattern=r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$",
        max_length=200,
        description="Owner and name",
        examples=["octocat/hello-world"],
    ),
]
# git reads a leading dash as an option.
GitRef = Annotated[str, Field(pattern=r"^[A-Za-z0-9_][A-Za-z0-9_./+@#-]*$", max_length=250)]
RelativePath = Annotated[str, Field(pattern=r"^[A-Za-z0-9_.@-][A-Za-z0-9_./@-]*$", max_length=200)]


def download(content: str, name: str) -> PlainTextResponse:
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-")
    return PlainTextResponse(content, headers={"Content-Disposition": f'attachment; filename="{name}"'})
