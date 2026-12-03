from math import fsum, isclose
from typing import Annotated, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from pydantic_core import PydanticSerializationError

from src.dto.ClassDefinitionDriverDTO import ClassDefinitionDriverDTO
from src.dto.ClassificationDriverDTO import ClassificationDriverDTO
from src.dto.HeatmapFeaturesDriverDTO import HeatmapFeaturesDriverDTO


class GenerateTextualReportDriverDTO(BaseModel):
    """Closed textual allowlist; the v1 bridge discards old arguments immediately.

    Legacy input is only for the local v1 template. It cannot be exported through
    toProviderDict, and never retains patient_context or metadata as attributes.
    Descriptions must already have been authorized by the caller's data policy.
    """

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, allow_inf_nan=False, hide_input_in_errors=True)
    # Absolute tolerance for finite normalized scores crossing serialization boundaries.
    SCORE_TOLERANCE: ClassVar[float] = 1e-6

    classification: ClassificationDriverDTO
    llm_version: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    classes: list[ClassDefinitionDriverDTO] | None = None
    class_scores: dict[str, Annotated[float, Field(ge=0, le=1)]] | None = None
    heatmap_features: HeatmapFeaturesDriverDTO | None = None
    prompt_version: Annotated[str, StringConstraints(min_length=1, max_length=64)] | None = None
    route: Literal["benigno", "maligno"] | None = None
    binary_scores: dict[Literal["benigno", "maligno"], Annotated[float, Field(ge=0, le=1)]] | None = None
    binary_heatmap_features: HeatmapFeaturesDriverDTO | None = None

    def __init__(self, *args, **data) -> None:
        if args:
            legacy_names = ("classification", "confidence", "metadata", "patient_context", "llm_version")
            if len(args) > len(legacy_names) or any(name in data for name in legacy_names[:len(args)]):
                raise TypeError("Invalid legacy textual arguments")
            data = {**dict(zip(legacy_names, args)), **data}
            if data.get("llm_version") != "v1":
                raise TypeError("Positional textual arguments are only supported for legacy v1")
        if data.get("llm_version") == "v1" and isinstance(data.get("classification"), str):
            # Transition adapter for the existing service; forbidden values are not retained.
            data.pop("metadata", None)
            data.pop("patient_context", None)
            confidence = data.pop("confidence", None)
            data["classification"] = {"id": data["classification"], "confidence": confidence}
        super().__init__(**data)

    @model_validator(mode="after")
    def validateProfile(self) -> "GenerateTextualReportDriverDTO":
        if self.llm_version != "v1":
            if self.classification.label is None or self.classification.binary is None:
                raise ValueError("Textual profile requires full winning classification")
            if self.class_scores is None or self.prompt_version is None or self.classes is None or self.heatmap_features is None:
                raise ValueError("Textual profile requires classes, class_scores, heatmap_features and prompt_version")
            if self.classification.id not in self.class_scores:
                raise ValueError("Winning class must be present in class_scores")
            ids = [item.id for item in self.classes]
            if len(ids) < 2 or len(ids) != len(set(ids)) or set(ids) != set(self.class_scores):
                raise ValueError("Classes and scores must have identical unique IDs for at least two classes")
            if not isclose(fsum(self.class_scores.values()), 1.0, rel_tol=0, abs_tol=self.SCORE_TOLERANCE):
                raise ValueError("Class scores must sum approximately to one")
            winning_score = self.class_scores[self.classification.id]
            if not isclose(self.classification.confidence, winning_score, rel_tol=0, abs_tol=self.SCORE_TOLERANCE):
                raise ValueError("Confidence must match the winning class score")
            if any(score > winning_score for score in self.class_scores.values()):
                raise ValueError("Winning class score cannot be lower than another class score")
            winning_class = next(item for item in self.classes if item.id == self.classification.id)
            if self.classification.label != winning_class.label or self.classification.binary != winning_class.binary:
                raise ValueError("Winning label and binary must match the configured class")
            if self.heatmap_features.target_class != self.classification.id:
                raise ValueError("Heatmap target must be winning class")
            composite = (self.route, self.binary_scores, self.binary_heatmap_features)
            if any(value is not None for value in composite):
                if any(value is None for value in composite):
                    raise ValueError("Composite textual input must be complete")
                if set(self.binary_scores) != {"benigno", "maligno"}:
                    raise ValueError("Binary scores must contain both routes")
                if not isclose(fsum(self.binary_scores.values()), 1.0, rel_tol=0, abs_tol=self.SCORE_TOLERANCE):
                    raise ValueError("Binary scores must sum approximately to one")
                if self.classification.binary != self.route:
                    raise ValueError("Classification route differs from binary route")
                if (self.binary_heatmap_features.stage != "binary"
                        or self.binary_heatmap_features.target_class != self.route):
                    raise ValueError("Binary heatmap must target the route")
            if self.llm_version == "v3":
                if any(value is None for value in composite):
                    raise ValueError("V3 textual input requires the complete composite result")
                if self.prompt_version != "v3":
                    raise ValueError("V3 textual input requires prompt v3")
                if (self.heatmap_features.feature_schema_version != "v3"
                        or self.binary_heatmap_features.feature_schema_version != "v3"
                        or self.heatmap_features.stage != "branch"):
                    raise ValueError("V3 textual input requires V3 branch and binary heatmaps")
        return self

    @property
    def confidence(self) -> float:
        """Read-only compatibility for the legacy local template."""
        return self.classification.confidence

    def toDict(self) -> dict:
        try:
            out = self.model_dump(mode="json", warnings="error")
        except PydanticSerializationError:
            # A mutated nested value may contain sensitive input. Neither emit a
            # serializer warning nor expose its original exception in logs.
            raise ValueError("invalid_textual_input") from None
        for name in ("classes", "class_scores", "heatmap_features", "prompt_version",
                     "route", "binary_scores", "binary_heatmap_features"):
            if out[name] is None:
                del out[name]
        if out.get("classes") is not None:
            for item in out["classes"]:
                if item.get("description") is None:
                    item.pop("description", None)
        return out

    def toProviderDict(self) -> dict:
        if self.llm_version == "v1":
            raise ValueError("Legacy profile is local-template only")
        # Revalidate mutable nested collections immediately before transport.
        validated = type(self).model_validate(self.toDict())
        if validated.llm_version != "v3":
            return validated.toDict()

        def mapProjection(features: HeatmapFeaturesDriverDTO) -> dict | None:
            if features.status != "available":
                return None
            return {
                "dominant_region": features.dominant_region,
                "dominant_region_share": features.dominant_region_share,
                "high_activation_fraction": features.high_activation_fraction,
            }

        return {
            "classification": validated.classification.model_dump(mode="json"),
            "classes": [
                {key: value for key, value in item.model_dump(mode="json").items()
                 if key in {"id", "label", "binary"}}
                for item in validated.classes
            ],
            "branch_scores": dict(validated.class_scores),
            "route": validated.route,
            "binary_scores": dict(validated.binary_scores),
            "llm_version": validated.llm_version,
            "prompt_version": validated.prompt_version,
            "heatmaps": {
                "binary": mapProjection(validated.binary_heatmap_features),
                "branch": mapProjection(validated.heatmap_features),
            },
        }
