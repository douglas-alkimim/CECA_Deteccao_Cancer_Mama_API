from dataclasses import asdict

from src.dto.PredictionResultDriverDTO import PredictionResultDriverDTO


def test_legacy_prediction_preserves_images_without_reclassifying():
    dto = PredictionResultDriverDTO("cancer", 0.982, "map", "original", {"synthetic": True})
    assert dto.binary_classification is None and dto.class_scores is None
    assert asdict(dto)["input_image_base64"] == "original"


def test_winner_binary_is_distinct_from_aggregated_binary_scores():
    dto = PredictionResultDriverDTO(
        "a", 0.4, None, "original", {}, classification_label="Classe A", binary_classification="benigno",
        class_scores={"a": 0.4, "b": 0.35, "c": 0.25}, binary_scores={"benigno": 0.4, "maligno": 0.6},
        heatmap_features={"status": "unavailable"}, model_snapshot={"pre_diagnosis_version": "synthetic-v1"},
    )
    out = asdict(dto)
    assert out["binary_classification"] == "benigno"
    assert out["binary_scores"]["maligno"] == 0.6
