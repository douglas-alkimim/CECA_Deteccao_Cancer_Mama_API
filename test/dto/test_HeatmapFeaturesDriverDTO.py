import pytest
from pydantic import ValidationError

from src.dto.HeatmapFeaturesDriverDTO import HeatmapFeaturesDriverDTO


def test_unavailable_features_keep_threshold_and_null_aggregates():
    dto = HeatmapFeaturesDriverDTO(target_class="a", status="unavailable")
    out = dto.model_dump()
    assert out["high_activation_threshold"] == 0.7
    assert out["high_activation_fraction"] is None
    assert set(out["quadrant_activation_share"].values()) == {None}


def test_available_aggregate_fixture_and_synthetic_flag():
    dto = HeatmapFeaturesDriverDTO(
        target_class="a", status="available", high_activation_fraction=0.25, synthetic=True,
        quadrant_activation_share={"upper_left": 0.0, "upper_right": 0.25, "lower_left": 0.25, "lower_right": 0.5},
    )
    assert dto.model_dump()["synthetic"] is True


@pytest.mark.parametrize("extra", [{"matrix": [[1]]}, {"high_activation_threshold": float("inf")}, {"high_activation_fraction": 0.25}])
def test_unavailable_rejects_data_outside_schema(extra):
    with pytest.raises(ValidationError):
        HeatmapFeaturesDriverDTO(target_class="a", status="unavailable", **extra)


def test_v3_requires_closed_dominant_region_for_available_map():
    common = {
        "feature_schema_version": "v3", "stage": "branch", "component_role": "malignant_branch",
        "model_version": "model-v3", "bundle_id": "bundle-v3", "checkpoint_sha256": "a" * 64,
        "target_class": "PC", "status": "available", "high_activation_fraction": 0.2,
        "quadrant_activation_share": {"upper_left": 0.25, "upper_right": 0.25,
                                      "lower_left": 0.25, "lower_right": 0.25},
    }
    dto = HeatmapFeaturesDriverDTO(
        **common, dominant_region="upper_right", dominant_region_share=0.4
    )
    assert dto.dominant_region == "upper_right"
    for mutation in ({"dominant_region": None}, {"dominant_region_share": None},
                     {"dominant_region": "anatomical_left"}):
        with pytest.raises(ValidationError):
            HeatmapFeaturesDriverDTO(**{**common, "dominant_region": "upper_right",
                                        "dominant_region_share": 0.4, **mutation})
