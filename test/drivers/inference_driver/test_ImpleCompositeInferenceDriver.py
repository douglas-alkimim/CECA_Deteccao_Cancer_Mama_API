import math

import numpy as np
import pytest
import torch

from src.drivers.inference_driver.ImpleCompositeInferenceDriver import ImpleCompositeInferenceDriver
from src.dto.PredictionResultDriverDTO import PredictionResultDriverDTO
from src.services.RunHistopathologyInferenceService import RunHistopathologyInferenceService


def _features(stage, role, target):
    return {
        "feature_schema_version": "v2", "stage": stage, "component_role": role,
        "target_class": target, "model_version": "model-v3", "bundle_id": "bundle-v3",
        "checkpoint_sha256": "a" * 64, "method": "grad_cam", "normalization": "min_max_per_image",
        "status": "available", "high_activation_threshold": 0.7,
        "high_activation_fraction": 0.2,
        "quadrant_activation_share": {"upper_left": 0.25, "upper_right": 0.25,
                                      "lower_left": 0.25, "lower_right": 0.25},
        "synthetic": False,
    }


def _snapshot():
    return {
        "schema_version": 2, "bundle_id": "bundle-v3",
        "components": [
            {"role": "binary", "classes": [{"id": "benigno"}, {"id": "maligno"}]},
            {"role": "benign_branch", "classes": [{"id": "F"}, {"id": "TA"}, {"id": "desconhecido"}]},
            {"role": "malignant_branch", "classes": [{"id": "DC"}, {"id": "MC"}, {"id": "PC"}, {"id": "desconhecido"}]},
        ],
    }


def _prediction():
    branch = {"DC": 0.1, "MC": 0.2, "PC": 0.3, "desconhecido": 0.4}
    return PredictionResultDriverDTO(
        classification="desconhecido", classification_label="Desconhecido", confidence=0.4,
        binary_classification="maligno", class_scores=dict(branch), binary_scores={"benigno": 0.2, "maligno": 0.8},
        heatmap_base64="branch", input_image_base64="image", metadata={},
        heatmap_features=_features("branch", "malignant_branch", "desconhecido"),
        route="maligno", final_class="desconhecido", branch_scores=branch,
        binary_heatmap_base64="binary", binary_heatmap_features=_features("binary", "binary", "maligno"),
        bundle_id="bundle-v3",
    )


def test_binary_tie_routes_deterministically_to_malignant_and_branch_tie_uses_first_class():
    winner, scores = ImpleCompositeInferenceDriver._scores("binary", torch.tensor([[0.0]]))
    assert winner == 1 and scores == [0.5, 0.5]
    winner, scores = ImpleCompositeInferenceDriver._scores("benign_branch", torch.zeros(1, 3))
    assert winner == 0 and all(math.isclose(score, 1 / 3) for score in scores)


def test_composite_result_accepts_unknown_winner_and_two_distinct_maps():
    result = _prediction()
    RunHistopathologyInferenceService._validateCompositeResult(result, _snapshot())
    assert result.final_class == "desconhecido"
    assert result.binary_heatmap_features["stage"] == "binary"
    assert result.heatmap_features["stage"] == "branch"


@pytest.mark.parametrize("change", ["mixed_branch", "route_map", "missing_map"])
def test_composite_result_rejects_mixed_scores_or_map_inconsistency(change):
    result = _prediction()
    if change == "mixed_branch":
        result.branch_scores = {"F": 0.6, "TA": 0.4}
        result.class_scores = dict(result.branch_scores)
    elif change == "route_map":
        result.binary_heatmap_features["target_class"] = "benigno"
    else:
        result.binary_heatmap_base64 = None
    with pytest.raises(ValueError):
        RunHistopathologyInferenceService._validateCompositeResult(result, _snapshot())


def _v3Driver():
    driver = object.__new__(ImpleCompositeInferenceDriver)
    driver._threshold = 0.7
    driver._feature_schema_version = "v3"
    driver._snapshot = {"pre_diagnosis_version": "breakhis-three-model-v3",
                        "bundle_id": "breakhis-three-model-v3-20261202"}
    driver._components = {"binary": {"checkpoint_sha256": "a" * 64}}
    return driver


@pytest.mark.parametrize("index,region", list(enumerate((
    "upper_left", "upper_center", "upper_right",
    "center_left", "center", "center_right",
    "lower_left", "lower_center", "lower_right",
))))
def test_v3_native_grid_maps_each_unit_hotspot_to_one_closed_region(index, region):
    matrix = np.zeros((3, 3), dtype=np.float64)
    matrix.flat[index] = 1.0
    normalized, features = _v3Driver()._describe("binary", "maligno", matrix)
    assert normalized.shape == (3, 3)
    assert features["feature_schema_version"] == "v3"
    assert features["dominant_region"] == region
    assert features["dominant_region_share"] == pytest.approx(1.0)


def test_v3_region_tie_uses_row_major_and_degenerate_grids_are_unavailable():
    matrix = np.zeros((3, 3), dtype=np.float64)
    matrix[0, 0] = matrix[0, 1] = 1.0
    _, features = _v3Driver()._describe("binary", "maligno", matrix)
    assert features["dominant_region"] == "upper_left"
    assert features["dominant_region_share"] == pytest.approx(0.5)
    for invalid in (np.zeros((3, 3)), np.full((3, 3), np.nan), np.array([[0., 1.], [0., 0.]])):
        normalized, unavailable = _v3Driver()._describe("binary", "maligno", invalid)
        assert normalized is None and unavailable["status"] == "unavailable"
        assert unavailable["dominant_region"] is None
