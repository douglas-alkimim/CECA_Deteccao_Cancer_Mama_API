from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class TelemetryMetricDriverDTO(BaseModel):
    """Low-cardinality metric dimensions; identifiers/hashes belong to internal events."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, allow_inf_nan=False)

    name: str
    value: Annotated[float, Field(ge=0)]
    labels: dict[Literal["environment", "version", "provider", "fallback", "code", "endpoint", "method", "status", "queue", "job", "pool"], str] = Field(default_factory=dict)
