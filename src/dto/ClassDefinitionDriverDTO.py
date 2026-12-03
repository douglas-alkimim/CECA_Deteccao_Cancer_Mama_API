from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator


class ClassDefinitionDriverDTO(BaseModel):
    """An ordered class reference, never an observation or instruction."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    id: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    label: Annotated[str, StringConstraints(min_length=1, max_length=2000)]
    binary: Literal["benigno", "maligno"]
    description: Annotated[str, StringConstraints(min_length=1, max_length=2000)] | None = None

    @field_validator("id", "label", "description", mode="before")
    @classmethod
    def validateReferenceText(cls, value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Reference text must be a nonblank string")
        return value
