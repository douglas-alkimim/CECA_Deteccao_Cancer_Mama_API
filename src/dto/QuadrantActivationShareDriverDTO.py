from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class QuadrantActivationShareDriverDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, allow_inf_nan=False)

    upper_left: Annotated[float, Field(ge=0, le=1)] | None = None
    upper_right: Annotated[float, Field(ge=0, le=1)] | None = None
    lower_left: Annotated[float, Field(ge=0, le=1)] | None = None
    lower_right: Annotated[float, Field(ge=0, le=1)] | None = None
