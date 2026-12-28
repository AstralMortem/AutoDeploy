"""What the OpenAPI schema says about errors. FastAPI knows neither our error format nor our login."""

from typing import Any

from pydantic import BaseModel, Field


class Problem(BaseModel):
    """Every error but 422 looks like this."""

    detail: str = Field(description="For people. The wording can change", examples=["Project not found"])
    code: str = Field(description="For programs", examples=["project_not_found"])


class InvalidField(BaseModel):
    field: str = Field(description="Path in the request. Empty: the request as a whole", examples=["name"])
    message: str = Field(examples=["String should have at least 1 character"])


class InvalidRequest(BaseModel):
    """422: the request does not have the right format."""

    detail: str = Field(description="All messages in one line")
    fields: list[InvalidField]


def errors(texts: dict[int, str]) -> dict[int | str, dict[str, Any]]:
    """For `responses=` of an endpoint: what its own errors mean."""
    return {status: {"model": Problem, "description": text} for status, text in texts.items()}


def _refer(model: type[BaseModel], description: str) -> dict[str, Any]:
    schema = {"$ref": f"#/components/schemas/{model.__name__}"}
    return {"description": description, "content": {"application/json": {"schema": schema}}}


def add_common_errors(schema: dict[str, Any]) -> None:
    """Those that come from the login, the access check and the validation, not from an endpoint."""
    schemas = schema["components"]["schemas"]
    for name in ("HTTPValidationError", "ValidationError"):
        schemas.pop(name, None)
    template = "#/components/schemas/{model}"
    for model in (Problem, InvalidRequest):
        definition = model.model_json_schema(ref_template=template)
        schemas |= definition.pop("$defs", {})
        schemas[model.__name__] = definition
    for path, operations in schema["paths"].items():
        for method, operation in operations.items():
            responses = operation["responses"]
            if "422" in responses:
                responses["422"] = _refer(InvalidRequest, "The request does not have the right format")
            if "security" in operation:
                responses.setdefault("401", _refer(Problem, "The API token is missing, wrong or expired"))
                if method != "get":
                    text = "The API token is read-only, or your role is not enough"
                    responses.setdefault("403", _refer(Problem, text))
                if "_id}" in path:
                    text = "It does not exist, or you have no access to its project"
                    responses.setdefault("404", _refer(Problem, text))
            operation["responses"] = dict(sorted(responses.items()))
