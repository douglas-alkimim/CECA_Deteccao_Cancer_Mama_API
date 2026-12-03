"""Synthetic PyTorch/state_dict fixtures; no dataset, download or clinical claims."""

import base64
import hashlib
import importlib
import json
import os
import time
from pathlib import Path
from urllib.error import HTTPError, URLError

import cv2
import numpy as np
import pytest
import torch
from torch import nn

from src.config.ModelConfigLoader import ModelConfigLoader
from src.drivers.inference_driver.ImplePytorchInferenceDriver import ImplePytorchInferenceDriver
from src.dto.HeatmapFeaturesDriverDTO import HeatmapFeaturesDriverDTO
from src.dto.RunInferenceDriverDTO import RunInferenceDriverDTO


class _TinyClassifier(nn.Module):
    def __init__(self, output_count, hidden_dim):
        super().__init__()
        self.backbone = nn.Module()
        self.backbone.features = nn.Sequential(nn.Conv2d(3, 2, 1, bias=False))
        self.classifier = nn.Sequential(nn.Linear(2, hidden_dim), nn.Identity(), nn.Identity(),
                                        nn.Identity(), nn.Linear(hidden_dim, output_count))

    def forward(self, tensor):
        activation = self.backbone.features(tensor)
        return self.classifier(activation.mean(dim=(2, 3)))


@pytest.fixture(scope="module", autouse=True)
def singleThreadRuntime():
    previous = torch.get_num_threads()
    torch.set_num_threads(1)
    yield
    torch.set_num_threads(previous)


@pytest.fixture
def imagePath(tmp_path):
    rows, columns = np.indices((17, 23))
    image = np.stack(((rows * 15) % 256, (columns * 11) % 256, ((rows + columns) * 7) % 256), axis=2).astype(np.uint8)
    path = tmp_path / "synthetic.png"
    assert cv2.imwrite(str(path), image)
    return path


def writeFixture(tmp_path, logits=(0.0,), class_count=2, *, weights=None, config_extra=None, metadata=None):
    model = _TinyClassifier(len(logits), 2)
    with torch.no_grad():
        model.backbone.features[0].weight.zero_()
        model.backbone.features[0].weight[0, 0, 0, 0] = 1
        model.backbone.features[0].weight[1, 1, 0, 0] = 1
        model.classifier[0].weight.copy_(torch.eye(2))
        model.classifier[0].bias.zero_()
        model.classifier[4].weight.zero_()
        if weights is not None:
            model.classifier[4].weight.copy_(torch.tensor(weights))
        model.classifier[4].bias.copy_(torch.tensor(logits))
    checkpoint = tmp_path / "synthetic.pth"
    state = model.state_dict()
    torch.save(state if metadata is None else {"state_dict": state, "metadata": metadata}, checkpoint)
    config = {"model_version": "synthetic-v1", "classes": [
        {"id": f"class_{i}", "label": f"Synthetic {i}", "binary": "benigno" if i == 0 else "maligno"}
        for i in range(class_count)]}
    config.update(config_extra or {})
    config_path = tmp_path / "classes.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    return config_path, checkpoint


def buildDriver(paths, **kwargs):
    return ImplePytorchInferenceDriver(*paths, device="cpu", model_factory=_TinyClassifier, **kwargs)


def request(image_path, **kwargs):
    return RunInferenceDriverDTO(image_path=str(image_path), model_version="synthetic-v1", **kwargs)


def test_heatmap_callback_precedes_gradient_and_failure_removes_hooks(tmp_path, imagePath, monkeypatch):
    driver = buildDriver(writeFixture(tmp_path, weights=[[1.0, 1.0]]))
    order = []
    original_grad = torch.autograd.grad

    def observedGrad(*args, **kwargs):
        order.append("gradient")
        return original_grad(*args, **kwargs)

    monkeypatch.setattr(torch.autograd, "grad", observedGrad)
    driver.runInference(request(imagePath), on_heatmap_start=lambda: order.append("heatmap"))
    assert order == ["heatmap", "gradient"]

    def rejectedStage():
        raise RuntimeError("lease_lost")

    with pytest.raises(RuntimeError, match="lease_lost"):
        driver.runInference(request(imagePath), on_heatmap_start=rejectedStage)
    order.clear()
    driver.runInference(request(imagePath), on_heatmap_start=lambda: order.append("heatmap"))
    assert order == ["heatmap", "gradient"]
    assert not driver._target_layer._forward_hooks


@pytest.mark.parametrize("positive_id,winner", [(None, "class_1"), ("class_0", "class_0")])
def test_minimal_binary_tie_uses_positive_index(tmp_path, imagePath, positive_id, winner):
    extra = {} if positive_id is None else {"positive_class_id": positive_id}
    driver = buildDriver(writeFixture(tmp_path, config_extra=extra))
    result = driver.runInference(request(imagePath))
    assert result.classification == winner
    assert result.class_scores == {"class_0": 0.5, "class_1": 0.5}
    assert result.binary_classification == ("benigno" if winner == "class_0" else "maligno")
    assert result.confidence == 0.5
    assert result.heatmap_base64 is None
    assert result.heatmap_features["status"] == "unavailable"
    assert result.heatmap_features["synthetic"] is True
    assert base64.b64decode(result.input_image_base64) == imagePath.read_bytes()


def test_normalized_uploaded_bytes_bypass_path_resolution(tmp_path, imagePath, monkeypatch):
    driver = buildDriver(writeFixture(tmp_path))
    monkeypatch.setattr(driver, "_readImageBytes", lambda _path: pytest.fail("path must not be read"))
    content = imagePath.read_bytes()

    result = driver.runInference(RunInferenceDriverDTO(
        image_path="", image_bytes=content, model_version="synthetic-v1"
    ))

    assert base64.b64decode(result.input_image_base64) == content


def test_multiclass_winner_is_distinct_from_binary_score_sum(tmp_path, imagePath):
    driver = buildDriver(writeFixture(tmp_path, tuple(np.log([0.4, 0.35, 0.25])), 3))
    result = driver.runInference(request(imagePath))
    assert result.classification == "class_0"
    assert result.classification_label == "Synthetic 0"
    assert result.binary_classification == "benigno"
    assert result.confidence == pytest.approx(0.4)
    assert result.class_scores == pytest.approx({"class_0": 0.4, "class_1": 0.35, "class_2": 0.25})
    assert result.binary_scores == pytest.approx({"benigno": 0.4, "maligno": 0.6})
    assert sum(result.class_scores.values()) == pytest.approx(1, abs=1e-6)


@pytest.mark.parametrize("logits,winner", [((0, 0, 0), "class_0"), ((-1, 3, 3), "class_1"), ((-1000, 0, 1000), "class_2")])
def test_multiclass_order_ties_and_large_logits(tmp_path, imagePath, logits, winner):
    result = buildDriver(writeFixture(tmp_path, logits, 3)).runInference(request(imagePath))
    assert result.classification == winner
    assert all(0 <= score <= 1 for score in result.class_scores.values())


def test_single_load_reuses_model_and_snapshot_is_immutable(tmp_path, imagePath, monkeypatch):
    paths = writeFixture(tmp_path, (10,), weights=[[1, 0]])
    original = torch.load
    loads, factories = [], []

    def load(*args, **kwargs):
        loads.append(kwargs)
        return original(*args, **kwargs)

    def factory(outputs, hidden):
        factories.append((outputs, hidden))
        return _TinyClassifier(outputs, hidden)

    monkeypatch.setattr(torch, "load", load)
    driver = ImplePytorchInferenceDriver(*paths, device="cpu", model_factory=factory)
    snapshot = driver.getModelSnapshot()
    snapshot["classes"][0]["label"] = "Changed externally"
    first = driver.runInference(request(imagePath))
    paths[0].write_text("invalid now", encoding="utf-8")
    paths[1].write_bytes(b"changed after startup")
    second = driver.runInference(request(imagePath))
    assert first.class_scores == second.class_scores
    assert first.model_snapshot == second.model_snapshot
    assert first.model_snapshot["classes"][0]["label"] == "Synthetic 0"
    assert len(loads) == len(factories) == 1
    assert loads[0]["weights_only"] is True and loads[0]["map_location"] == "cpu"
    assert not driver._target_layer._forward_hooks
    assert not driver._target_layer._backward_hooks
    assert all(parameter.grad is None for parameter in driver._model.parameters())
    assert driver.load_duration_seconds > 0
    with pytest.raises(ValueError):
        buildDriver(paths)


@pytest.mark.parametrize("field,value", [("model_config_hash", "different"), ("model_effective_config_hash", "different"),
                                         ("checkpoint_hash", "different"),
                                         ("classes", []), ("heatmap_config", {}), ("architecture", "wrong")])
def test_snapshot_mismatch_fails_before_image_read(tmp_path, field, value):
    driver = buildDriver(writeFixture(tmp_path))
    snapshot = driver.getModelSnapshot()
    snapshot[field] = value
    with pytest.raises(ValueError) as caught:
        driver.runInference(request("missing.png", model_snapshot=snapshot))
    assert caught.value.args[0] == "model_snapshot_mismatch"


def test_version_mismatch_and_matching_combined_snapshot(tmp_path, imagePath):
    driver = buildDriver(writeFixture(tmp_path))
    with pytest.raises(ValueError) as caught:
        driver.runInference(RunInferenceDriverDTO("missing.png", model_version="other"))
    assert caught.value.args[0] == "invalid_model_version"
    snapshot = driver.getModelSnapshot()
    snapshot["textual_config"] = {"llm_version": "v2"}
    assert driver.runInference(request(imagePath, model_snapshot=snapshot)).classification == "class_1"


@pytest.mark.parametrize("bias,expected", [(10, [[0, 0.5], [1, 0]]), (-10, [[0.5, 0], [0, 1]])])
def test_binary_gradcam_uses_signed_winner_logit(tmp_path, bias, expected):
    driver = buildDriver(writeFixture(tmp_path, (bias,), weights=[[1, 0]]))
    tensor = torch.tensor([[[[-1., 1.], [2., -2.]], [[0., 0.], [0., 0.]], [[0., 0.], [0., 0.]]]])
    with torch.no_grad():
        winner, scores, matrix = driver._predictAndMap(tensor)
    normalized, features = driver._describeMap(matrix, f"class_{winner}")
    np.testing.assert_allclose(normalized, expected, atol=1e-6)
    assert winner == (1 if bias > 0 else 0)
    assert features["target_class"] == f"class_{winner}"
    assert not driver._target_layer._forward_hooks


@pytest.mark.parametrize("winner,expected", [(0, [[0, 0.5], [1, 0]]), (1, [[1, 0], [0, 0.5]]), (2, [[0.5, 0], [0, 1]])])
def test_multiclass_gradcam_targets_selected_channel(tmp_path, winner, expected):
    logits = [0, 0, 0]
    logits[winner] = 10
    driver = buildDriver(writeFixture(tmp_path, logits, 3, weights=[[1, 0], [0, 1], [-1, 0]]))
    tensor = torch.tensor([[[[-1., 1.], [2., -2.]], [[2., -2.], [-1., 1.]], [[0., 0.], [0., 0.]]]])
    selected, _, matrix = driver._predictAndMap(tensor)
    normalized, _ = driver._describeMap(matrix, f"class_{selected}")
    assert selected == winner
    np.testing.assert_allclose(normalized, expected, atol=1e-6)


def test_features_are_numeric_before_colorization_and_map_is_png(tmp_path, imagePath):
    driver = buildDriver(writeFixture(tmp_path, (10,), weights=[[1, 0]]))
    normalized, features = driver._describeMap(np.array([[2, 4], [4, 6]], dtype=float), "class_1")
    np.testing.assert_array_equal(normalized, [[0, 0.5], [0.5, 1]])
    assert features["high_activation_fraction"] == 0.25
    assert features["quadrant_activation_share"] == {"upper_left": 0.0, "upper_right": 0.25,
                                                    "lower_left": 0.25, "lower_right": 0.5}
    result = driver.runInference(request(imagePath))
    assert result.heatmap_features["status"] == "available"
    HeatmapFeaturesDriverDTO.model_validate(result.heatmap_features)
    encoded = base64.b64decode(result.heatmap_base64)
    assert encoded.startswith(b"\x89PNG\r\n\x1a\n")
    decoded = cv2.imdecode(np.frombuffer(encoded, dtype=np.uint8), cv2.IMREAD_COLOR)
    assert decoded.shape == (17, 23, 3)


@pytest.mark.parametrize("matrix", [None, np.zeros((0, 2)), np.zeros((2, 2)), np.ones((2, 2)),
                                    np.array([[0, np.nan]]), np.array([[0, np.inf]]), np.array([[0, 1e-12]])])
def test_invalid_maps_have_null_aggregates_and_no_fabricated_image(tmp_path, matrix):
    driver = buildDriver(writeFixture(tmp_path))
    normalized, features = driver._describeMap(matrix, "class_1")
    assert normalized is None
    assert features["status"] == "unavailable"
    assert features["high_activation_fraction"] is None
    assert set(features["quadrant_activation_share"].values()) == {None}
    assert driver._encodeMap(normalized, np.zeros((2, 2, 3), dtype=np.uint8)) is None


def test_odd_dimensions_empty_quadrants_and_inclusive_threshold(tmp_path):
    driver = buildDriver(writeFixture(tmp_path), high_activation_threshold=0.5)
    _, features = driver._describeMap(np.array([[0., 0.5, 1.]]), "class_1")
    assert features["high_activation_fraction"] == pytest.approx(2 / 3)
    assert features["quadrant_activation_share"] == {"upper_left": 0.0, "upper_right": 0.0,
                                                    "lower_left": 0.0, "lower_right": 1.0}


@pytest.mark.parametrize("threshold", [float("nan"), float("inf"), -0.1, 1.1, True, "0.7"])
def test_threshold_validation_precedes_loading(tmp_path, threshold):
    with pytest.raises(ValueError, match="threshold"):
        ImplePytorchInferenceDriver(tmp_path / "absent.json", high_activation_threshold=threshold)


@pytest.mark.parametrize("logits,classes,extra", [((1, 2, 3), 2, {}), ((1,), 3, {}),
                                                 ((1,), 2, {"output_type": "class_logits"}),
                                                 ((1, 2), 2, {"output_type": "one_logit"}),
                                                 ((1, 2), 2, {"positive_class_id": "class_1"})])
def test_incompatible_head_fails_at_startup(tmp_path, logits, classes, extra):
    with pytest.raises(ValueError) as caught:
        buildDriver(writeFixture(tmp_path, logits, classes, config_extra=extra))
    assert caught.value.args[0] == "model_configuration_invalid"


@pytest.mark.parametrize("mutation", ["missing", "unexpected", "bad_shape", "nonfinite", "unsafe"])
def test_strict_safe_checkpoint_loading(tmp_path, mutation):
    paths = writeFixture(tmp_path)
    state = torch.load(paths[1], weights_only=True)
    if mutation == "missing":
        state.pop("backbone.features.0.weight")
    elif mutation == "unexpected":
        state["unrecognized.weight"] = torch.ones(1)
    elif mutation == "bad_shape":
        state["classifier.4.bias"] = torch.zeros(2)
    elif mutation == "nonfinite":
        state["classifier.4.bias"][0] = float("nan")
    else:
        state = _TinyClassifier(1, 2)
    torch.save(state, paths[1])
    with pytest.raises(ValueError) as caught:
        buildDriver(paths)
    assert caught.value.args[0] == "model_configuration_invalid"
    assert str(tmp_path) not in str(caught.value)


def test_missing_and_invalid_image_fail_without_prediction(tmp_path):
    driver = buildDriver(writeFixture(tmp_path))
    with pytest.raises(FileNotFoundError) as caught:
        driver.runInference(request(tmp_path / "absent.png"))
    assert caught.value.args[0] == "image_not_found"
    assert len(caught.value.args) == 2 and str(tmp_path) not in str(caught.value)
    invalid = tmp_path / "invalid.png"
    invalid.write_bytes(b"not-an-image")
    with pytest.raises(ValueError) as caught:
        driver.runInference(request(invalid))
    assert caught.value.args[0] == "image_invalid"
    assert len(caught.value.args) == 2 and str(tmp_path) not in str(caught.value)


@pytest.mark.parametrize("failure,error_type,code", [
    (HTTPError("https://source.invalid/private", 404, "private payload", None, None), FileNotFoundError, "image_not_found"),
    (HTTPError("https://source.invalid/private", 503, "private payload", None, None), ConnectionError, "image_source_unavailable"),
    (URLError("private payload"), ConnectionError, "image_source_unavailable"),
])
def test_image_source_errors_have_builtin_type_and_sanitized_code(tmp_path, monkeypatch, failure, error_type, code):
    driver = buildDriver(writeFixture(tmp_path))
    module = importlib.import_module("src.drivers.inference_driver.ImplePytorchInferenceDriver")

    def failRequest(*args, **kwargs):
        raise failure

    monkeypatch.setattr(module, "urlopen", failRequest)
    with pytest.raises(error_type) as caught:
        driver._readImageBytes("https://source.invalid/private")
    assert caught.value.args[0] == code
    assert len(caught.value.args) == 2 and "private" not in str(caught.value)


@pytest.mark.parametrize("content", ["invalid json private payload", '{"model_version":"private payload"}'])
def test_configuration_errors_have_stable_builtin_contract(tmp_path, content):
    path = tmp_path / "private.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError) as caught:
        ImplePytorchInferenceDriver(path)
    assert caught.value.args[0] == "model_configuration_invalid"
    assert len(caught.value.args) == 2
    assert "private" not in str(caught.value) and str(tmp_path) not in str(caught.value)


def test_metadata_order_is_validated_and_hashes_are_content_based(tmp_path):
    metadata = {"architecture": "convnext_small", "class_ids": ["class_0", "class_1"],
                "positive_class_id": "class_1", "output_type": "one_logit"}
    paths = writeFixture(tmp_path, metadata=metadata)
    driver = buildDriver(paths)
    snapshot = driver.getModelSnapshot()
    assert snapshot["class_mapping_source"] == "checkpoint_metadata"
    assert snapshot["model_config_hash"] == hashlib.sha256(paths[0].read_bytes()).hexdigest()
    assert snapshot["checkpoint_hash"] == hashlib.sha256(paths[1].read_bytes()).hexdigest()
    assert str(tmp_path) not in json.dumps(snapshot)
    config = json.loads(paths[0].read_text())
    paths[0].write_text(json.dumps(config, sort_keys=True, indent=4), encoding="utf-8")
    reformatted = buildDriver(paths)
    reformatted_snapshot = reformatted.getModelSnapshot()
    assert reformatted_snapshot["model_config_hash"] == hashlib.sha256(paths[0].read_bytes()).hexdigest()
    assert reformatted_snapshot["model_config_hash"] != snapshot["model_config_hash"]
    assert reformatted_snapshot["model_effective_config_hash"] == snapshot["model_effective_config_hash"]
    with pytest.raises(ValueError) as caught:
        reformatted.runInference(request("absent.png", model_snapshot=snapshot))
    assert caught.value.args[0] == "model_snapshot_mismatch"
    metadata["class_ids"].reverse()
    with pytest.raises(ValueError, match="metadata"):
        buildDriver(writeFixture(tmp_path, metadata=metadata))


@pytest.mark.parametrize("when", ["before_parse", "after_parse"])
def test_json_changed_during_parser_read_fails_before_checkpoint_load(tmp_path, monkeypatch, when):
    paths = writeFixture(tmp_path)
    original_load = ModelConfigLoader.loadConfig

    def changeDuringLoad(loader, config_path, checkpoint_path):
        path = Path(config_path)
        changed = json.loads(path.read_text(encoding="utf-8"))
        changed["classes"][0]["label"] = "Changed during loading"
        if when == "before_parse":
            path.write_text(json.dumps(changed), encoding="utf-8")
        result = original_load(loader, config_path, checkpoint_path)
        if when == "after_parse":
            path.write_text(json.dumps(changed), encoding="utf-8")
        return result

    def unexpectedCheckpointLoad(*args, **kwargs):
        pytest.fail("Checkpoint must not load after a configuration race")

    monkeypatch.setattr(ModelConfigLoader, "loadConfig", changeDuringLoad)
    monkeypatch.setattr(torch, "load", unexpectedCheckpointLoad)
    with pytest.raises(ValueError) as caught:
        buildDriver(paths)
    assert caught.value.args[0] == "model_configuration_invalid"
    assert "changed during loading" in str(caught.value)
    assert str(tmp_path) not in str(caught.value)


def test_description_changes_snapshot_but_not_predictions_and_restart_applies_weights(tmp_path, imagePath):
    paths = writeFixture(tmp_path, (3,))
    original = buildDriver(paths)
    config = json.loads(paths[0].read_text())
    config["classes"][0]["description"] = "Reference data only, no finding about this image."
    paths[0].write_text(json.dumps(config), encoding="utf-8")
    described = buildDriver(paths)
    assert original.runInference(request(imagePath)).class_scores == described.runInference(request(imagePath)).class_scores
    assert original.getModelSnapshot()["model_config_hash"] != described.getModelSnapshot()["model_config_hash"]
    state = torch.load(paths[1], weights_only=True)
    state["classifier.4.bias"][0] = -3
    torch.save(state, paths[1])
    restarted = buildDriver(paths)
    assert original.runInference(request(imagePath)).classification == "class_1"
    assert restarted.runInference(request(imagePath)).classification == "class_0"
    assert original.getModelSnapshot()["checkpoint_hash"] != restarted.getModelSnapshot()["checkpoint_hash"]


@pytest.mark.parametrize("metadata", [{"positive_class_id": "class_0"}, {"architecture": "resnext50_32x4d"},
                                      {"output_type": "class_logits"}])
def test_conflicting_checkpoint_metadata_fails(tmp_path, metadata):
    with pytest.raises(ValueError, match="metadata"):
        buildDriver(writeFixture(tmp_path, metadata=metadata))


def test_missing_checkpoint_and_minimal_environment_fallback(tmp_path, monkeypatch):
    paths = writeFixture(tmp_path)
    monkeypatch.setenv("MODEL_CHECKPOINT_PATH", str(paths[1]))
    driver = ImplePytorchInferenceDriver(paths[0], model_factory=_TinyClassifier, device="cpu")
    assert driver.getModelSnapshot()["output_type"] == "one_logit"
    paths[1].unlink()
    with pytest.raises(ValueError) as caught:
        buildDriver(paths)
    assert caught.value.args[0] == "model_configuration_invalid"


def test_preprocessing_matches_confirmed_rgb_imagenet_convention(tmp_path):
    driver = buildDriver(writeFixture(tmp_path))
    bgr = np.zeros((2, 3, 3), dtype=np.uint8)
    bgr[:, :, 2] = 255
    valid, encoded = cv2.imencode(".png", bgr)
    assert valid
    original, tensor = driver._prepareImage(encoded.tobytes())
    assert tensor.shape == (1, 3, 224, 224)
    np.testing.assert_array_equal(original, bgr)
    expected = (np.array([1., 0., 0.]) - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
    np.testing.assert_allclose(tensor[0, :, 10, 20].numpy(), expected, atol=1e-6)
    assert driver.getModelSnapshot()["preprocessing"]["color_space"] == "RGB"


def test_frozen_weights_still_allow_gradcam(tmp_path):
    driver = buildDriver(writeFixture(tmp_path, (10,), weights=[[1, 0]]))
    for parameter in driver._model.parameters():
        parameter.requires_grad_(False)
    tensor = torch.tensor([[[[-1., 1.], [2., -2.]], [[0., 0.], [0., 0.]], [[0., 0.], [0., 0.]]]])
    _, _, matrix = driver._predictAndMap(tensor)
    normalized, features = driver._describeMap(matrix, "class_1")
    assert normalized is not None and features["status"] == "available"


def test_convnext_constructor_uses_no_pretrained_weights_and_flattens_pool(tmp_path, imagePath, monkeypatch):
    module = importlib.import_module("src.drivers.inference_driver.ImplePytorchInferenceDriver")
    paths = writeFixture(tmp_path)
    state = torch.load(paths[1], weights_only=True)
    state["classifier.1.weight"] = torch.ones(2)
    state["classifier.1.bias"] = torch.zeros(2)
    state["classifier.1.running_mean"] = torch.zeros(2)
    state["classifier.1.running_var"] = torch.ones(2)
    state["classifier.1.num_batches_tracked"] = torch.tensor(0)
    torch.save(state, paths[1])
    calls = []

    class _TinyPooledBackbone(nn.Module):
        def __init__(self):
            super().__init__()
            self.features = nn.Sequential(nn.Conv2d(3, 2, 1, bias=False))
            self.classifier = nn.Sequential(nn.Identity(), nn.Flatten(1), nn.Linear(2, 3))

        def forward(self, tensor):
            return self.classifier(self.features(tensor).mean(dim=(2, 3), keepdim=True))

    def factory(**kwargs):
        calls.append(kwargs)
        return _TinyPooledBackbone()

    monkeypatch.setattr(module, "convnext_small", factory)
    driver = ImplePytorchInferenceDriver(*paths, device="cpu")
    assert driver.runInference(request(imagePath)).classification == "class_1"
    assert calls == [{"weights": None}]


def test_inference_failure_removes_hooks(tmp_path, imagePath, monkeypatch):
    driver = buildDriver(writeFixture(tmp_path))

    def invalidOutput(tensor):
        driver._model.backbone.features(tensor)
        return torch.tensor([[float("nan")]])

    monkeypatch.setattr(driver._model, "forward", invalidOutput)
    with pytest.raises(ValueError) as caught:
        driver.runInference(request(imagePath))
    assert caught.value.args[0] == "model_output_invalid"
    assert not driver._target_layer._forward_hooks


def test_torch_failure_is_sanitized_and_uses_runtime_error(tmp_path, imagePath, monkeypatch):
    driver = buildDriver(writeFixture(tmp_path))

    def failForward(tensor):
        raise RuntimeError("private payload and path")

    monkeypatch.setattr(driver._model, "forward", failForward)
    with pytest.raises(RuntimeError) as caught:
        driver.runInference(request(imagePath))
    assert caught.value.args == ("inference_failed", "Model inference failed")
    assert "private" not in str(caught.value)
    assert not driver._target_layer._forward_hooks


@pytest.mark.parametrize("raises", [False, True])
def test_heatmap_encoding_failure_is_sanitized_runtime_error(tmp_path, monkeypatch, raises):
    driver = buildDriver(writeFixture(tmp_path))

    def failEncode(*args, **kwargs):
        if raises:
            raise cv2.error("private payload")
        return False, None

    monkeypatch.setattr(cv2, "imencode", failEncode)
    with pytest.raises(RuntimeError) as caught:
        driver._encodeMap(np.array([[0., 1.], [0.5, 0.25]]), np.zeros((2, 2, 3), dtype=np.uint8))
    assert caught.value.args == ("heatmap_encoding_failed", "Heatmap could not be encoded")


@pytest.mark.skipif(os.environ.get("RUN_REAL_CHECKPOINT") != "1", reason="Explicit local real-checkpoint runtime exercise")
def test_supplied_binary_checkpoint_with_synthetic_image(imagePath, monkeypatch):
    root = Path(__file__).resolve().parents[3]
    module = importlib.import_module("src.drivers.inference_driver.ImplePytorchInferenceDriver")
    original = module.resnext50_32x4d
    calls = []

    def factory(**kwargs):
        calls.append(kwargs)
        return original(**kwargs)

    monkeypatch.setattr(module, "resnext50_32x4d", factory)
    started = time.perf_counter()
    driver = ImplePytorchInferenceDriver(root / "src/resources/models/binario-v1.json", device="cpu")
    loaded = time.perf_counter()
    result = driver.runInference(RunInferenceDriverDTO(str(imagePath), model_version="binario-v1"))
    finished = time.perf_counter()
    second = driver.runInference(RunInferenceDriverDTO(str(imagePath), model_version="binario-v1"))
    assert calls == [{"weights": None}]
    assert result.classification in {"benigno", "maligno"}
    assert result.class_scores == second.class_scores
    assert result.model_snapshot["architecture"] == "resnext50_32x4d"
    assert result.metadata["synthetic"] is False  # Real weights; only input is synthetic.
    assert result.model_snapshot["class_mapping_source"] == "checkpoint_metadata"
    assert result.model_snapshot["positive_class_id"] == "maligno"
    assert sum(result.class_scores.values()) == pytest.approx(1, abs=1e-6)
    assert not driver._target_layer._forward_hooks
    HeatmapFeaturesDriverDTO.model_validate(result.heatmap_features)
    print(json.dumps({"load_seconds": loaded - started, "inference_seconds": finished - loaded,
                      "reuse_seconds": time.perf_counter() - finished, "heatmap_status": result.heatmap_features["status"],
                      "checkpoint_hash": result.model_snapshot["checkpoint_hash"], "synthetic_input": True}))
