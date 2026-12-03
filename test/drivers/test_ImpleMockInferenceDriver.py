from src.drivers.ImpleMockInferenceDriver import ImpleMockInferenceDriver
from src.dto.RunInferenceDriverDTO import RunInferenceDriverDTO


def test_mock_reports_heatmap_stage_and_propagates_failure(tmp_path):
    import pytest

    path = tmp_path / "synthetic.png"
    path.write_bytes(b"synthetic")
    driver = ImpleMockInferenceDriver()
    calls = []
    driver.runInference(RunInferenceDriverDTO(str(path), model_version="v0"),
                        on_heatmap_start=lambda: calls.append("heatmap"))
    assert calls == ["heatmap"]

    def rejectedStage():
        raise RuntimeError("lease_lost")

    with pytest.raises(RuntimeError, match="lease_lost"):
        driver.runInference(RunInferenceDriverDTO(str(path), model_version="v0"),
                            on_heatmap_start=rejectedStage)


def test_mock_inference_returns_prediction():
    driver = ImpleMockInferenceDriver()
    result = driver.runInference(
        RunInferenceDriverDTO(
            image_path="mock://x",
            patient_context=None,
            model_version="v0",
        )
    )
    assert result.classification == "cancer"
    assert 0 <= result.confidence <= 1
    assert result.heatmap_base64 is None
    assert result.input_image_base64 is None
    assert result.metadata["synthetic"] is True
    assert result.heatmap_features["synthetic"] is True
    assert result.heatmap_features["method"] == "synthetic_image_copy"
    assert result.class_scores is result.binary_scores is result.binary_classification is None


def test_mock_inference_uses_same_base64_for_heatmap_and_input(tmp_path):
    image_file = tmp_path / "sample.png"
    image_file.write_bytes(b"fake-png-bytes")
    driver = ImpleMockInferenceDriver()
    result = driver.runInference(
        RunInferenceDriverDTO(
            image_path=str(image_file),
            patient_context=None,
            model_version="v0",
        )
    )
    assert result.input_image_base64 is not None
    assert result.heatmap_base64 == result.input_image_base64
    assert result.heatmap_features["status"] == "unavailable"
    assert result.heatmap_features["high_activation_fraction"] is None


def test_mock_inference_accepts_persisted_uploaded_bytes_without_a_path():
    import base64

    result = ImpleMockInferenceDriver().runInference(
        RunInferenceDriverDTO(image_path="", image_bytes=b"normalized", model_version="v0")
    )

    assert base64.b64decode(result.input_image_base64) == b"normalized"
    assert result.heatmap_base64 == result.input_image_base64


def test_configured_multiclass_fixture_is_copied_and_explicitly_synthetic():
    from src.dto.PredictionResultDriverDTO import PredictionResultDriverDTO
    from src.dto.HeatmapFeaturesDriverDTO import HeatmapFeaturesDriverDTO

    fixture = PredictionResultDriverDTO(
        classification="a", confidence=0.4, heatmap_base64=None, input_image_base64=None, metadata={},
        classification_label="Synthetic A", binary_classification="benigno",
        class_scores={"a": 0.4, "b": 0.35, "c": 0.25}, binary_scores={"benigno": 0.4, "maligno": 0.6},
        heatmap_features=HeatmapFeaturesDriverDTO(target_class="a", status="unavailable").model_dump(),
    )
    driver = ImpleMockInferenceDriver(fixture, model_version="synthetic-v1")
    result = driver.runInference(RunInferenceDriverDTO("ignored", model_version="synthetic-v1"))
    assert result.binary_classification == "benigno"
    assert result.binary_scores["maligno"] == 0.6
    assert result.metadata["mock"] is result.metadata["synthetic"] is True
    assert result.heatmap_features["method"] == "synthetic_fixture"
    assert result.heatmap_features["synthetic"] is True
    result.class_scores["a"] = 0
    assert driver.runInference(RunInferenceDriverDTO("ignored", model_version="synthetic-v1")).class_scores["a"] == 0.4
    assert fixture.metadata == {}


def test_mock_rejects_unregistered_version():
    import pytest

    with pytest.raises(ValueError) as caught:
        ImpleMockInferenceDriver().runInference(RunInferenceDriverDTO("ignored", model_version="other"))
    assert caught.value.args[0] == "invalid_model_version"
