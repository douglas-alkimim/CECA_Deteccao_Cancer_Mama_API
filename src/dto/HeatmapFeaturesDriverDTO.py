from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator, field_validator

from src.dto.QuadrantActivationShareDriverDTO import QuadrantActivationShareDriverDTO


class HeatmapFeaturesDriverDTO(BaseModel):
    """Small aggregate schema; never accepts a map, pixels or arbitrary metadata."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, allow_inf_nan=False)

    feature_schema_version: Literal["v1", "v2", "v3"] = "v1"
    stage: Literal["binary", "branch"] | None = None
    component_role: Literal["binary", "benign_branch", "malignant_branch"] | None = None
    model_version: Annotated[str, StringConstraints(min_length=1, max_length=64)] | None = None
    bundle_id: Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]{0,63}$")] | None = None
    checkpoint_sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")] | None = None
    method: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)] = "grad_cam"
    target_class: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    status: Literal["available", "unavailable"]
    normalization: Literal["min_max_per_image"] = "min_max_per_image"
    high_activation_threshold: Annotated[float, Field(ge=0, le=1)] = 0.7
    high_activation_fraction: Annotated[float, Field(ge=0, le=1)] | None = None
    quadrant_activation_share: QuadrantActivationShareDriverDTO = Field(default_factory=QuadrantActivationShareDriverDTO)
    dominant_region: Literal[
        "upper_left", "upper_center", "upper_right",
        "center_left", "center", "center_right",
        "lower_left", "lower_center", "lower_right",
    ] | None = None
    dominant_region_share: Annotated[float, Field(ge=0, le=1)] | None = None
    synthetic: bool = False

    @field_validator("target_class")
    @classmethod
    def validateTargetClass(cls, value):
        if not value.strip():
            raise ValueError("Target class cannot be blank")
        return value

    @model_validator(mode="after")
    def validateAvailability(self) -> "HeatmapFeaturesDriverDTO":
        provenance = (self.stage, self.component_role, self.model_version, self.bundle_id, self.checkpoint_sha256)
        if self.feature_schema_version in {"v2", "v3"}:
            if any(value is None for value in provenance):
                raise ValueError("Composite heatmap requires provenance")
            if (self.stage == "binary") != (self.component_role == "binary"):
                raise ValueError("Heatmap stage and component role differ")
        elif any(value is not None for value in provenance):
            raise ValueError("V1 heatmap cannot carry composite provenance")
        shares = list(self.quadrant_activation_share.model_dump().values())
        if self.status == "unavailable":
            if (self.high_activation_fraction is not None or any(value is not None for value in shares)
                    or self.dominant_region is not None or self.dominant_region_share is not None):
                raise ValueError("Unavailable heatmap must have null aggregates")
        elif self.high_activation_fraction is None:
            raise ValueError("Available heatmap requires activation fraction")
        elif any(value is not None for value in shares):
            if any(value is None for value in shares) or abs(sum(shares) - 1.0) > 1e-6:
                raise ValueError("Quadrant shares must be all null or normalized")
        if self.feature_schema_version == "v3" and self.status == "available":
            if self.dominant_region is None or self.dominant_region_share is None:
                raise ValueError("V3 available heatmap requires a dominant region")
        elif self.dominant_region is not None or self.dominant_region_share is not None:
            raise ValueError("Dominant region is available only in V3")
        return self
