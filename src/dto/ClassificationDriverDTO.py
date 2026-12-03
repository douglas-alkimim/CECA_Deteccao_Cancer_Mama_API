from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints, Field, field_validator


class ClassificationDriverDTO(BaseModel):
    """Authoritative winning class; missing labels are reserved for legacy v1."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, allow_inf_nan=False)

    id: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    confidence: Annotated[float, Field(ge=0, le=1)]
    label: Annotated[str, StringConstraints(min_length=1, max_length=2000)] | None = None
    binary: Literal["benigno", "maligno"] | None = None

    @field_validator("id", "label")
    @classmethod
    def validateReferenceText(cls, value):
        if value is not None and not value.strip():
            raise ValueError("Reference text cannot be blank")
        return value

    def __str__(self) -> str:
        return self.id
