import threading
import time
import base64
from unittest.mock import MagicMock

import pytest

from src.drivers.ImpleLoadedInferenceRegistryDriver import ImpleLoadedInferenceRegistryDriver
from src.drivers.ImpleLoadedTextualReportRegistryDriver import ImpleLoadedTextualReportRegistryDriver
from src.dto.ImagePathDriverDTO import ImagePathDriverDTO
from src.errors.DomainValidationError import DomainValidationError
from src.errors.InfrastructureError import InfrastructureError
from src.services.RunHistopathologyInferenceService import RunHistopathologyInferenceService
from test.services.processing_fixtures import predictionResult, reportRow
from test.drivers.registry_fixtures import LoadedInference, LoadedText, modelSnapshot, textualSnapshot


def setupInference(**kwargs):
    image, inference, text, driver = (MagicMock() for _ in range(4))
    image.resolveImagePath.return_value = ImagePathDriverDTO("PRIVATE_PATH", True, "available")
    inference.resolveInferenceDriver.return_value = driver
    def infer(dto, *, on_heatmap_start):
        on_heatmap_start()
        return predictionResult()
    driver.runInference.side_effect = infer
    return RunHistopathologyInferenceService(image, inference, text, **kwargs), image, inference, text, driver


def test_inference_resolves_both_snapshots_omits_patient_data_and_calls_stage_callback():
    service, image, inference, text, driver = setupInference()
    row, callback = reportRow(), MagicMock()
    result = service.runInference(row, callback)
    inference.resolveInferenceDriver.assert_called_once_with("synthetic-v1", row.model_snapshot)
    text.resolveTextualReportDriver.assert_called_once_with("v2", row.model_snapshot)
    callback.assert_called_once()
    request = driver.runInference.call_args.args[0]
    assert request.patient_context is None and "textual_config" not in request.model_snapshot
    assert result.heatmap_base64 is None
    assert result.metadata["synthetic"] is True
    assert "PRIVATE_METADATA" not in str(result.metadata)
    assert image.resolveImagePath.call_args.args[0].owner_id == row.owner_id


def test_uploaded_source_decodes_persisted_normalized_bytes_without_remote_lookup():
    service, image, _, _, driver = setupInference()
    row = reportRow()
    row.image_source = "uploaded_image"
    row.image_id = None
    row.payload["input_image_base64"] = base64.b64encode(b"normalized-image").decode("ascii")

    service.runInference(row, MagicMock())

    image.resolveImagePath.assert_not_called()
    request = driver.runInference.call_args.args[0]
    assert request.image_path == ""
    assert request.image_bytes == b"normalized-image"


@pytest.mark.parametrize("encoded", [None, "not-base64", ""])
def test_uploaded_source_rejects_missing_or_invalid_persisted_bytes(encoded):
    service, image, _, _, driver = setupInference()
    row = reportRow()
    row.image_source = "uploaded_image"
    row.image_id = None
    row.payload["input_image_base64"] = encoded

    with pytest.raises(DomainValidationError) as failure:
        service.runInference(row, MagicMock())

    assert failure.value.code == "image_invalid"
    image.resolveImagePath.assert_not_called()
    driver.runInference.assert_not_called()


@pytest.mark.parametrize("state,error_type", [("missing", DomainValidationError), ("unavailable", InfrastructureError)])
def test_image_disappearing_or_unavailable_aborts_inference(state, error_type):
    service, image, _, _, driver = setupInference()
    image.resolveImagePath.return_value = ImagePathDriverDTO("PRIVATE_PATH", False, state)
    with pytest.raises(error_type):
        service.runInference(reportRow(), MagicMock())
    driver.runInference.assert_not_called()


@pytest.mark.parametrize("registry_name", ["inference", "textual"])
def test_snapshot_mismatch_never_fetches_image_or_calls_model(registry_name):
    service, image, inference, text, driver = setupInference()
    target = inference.resolveInferenceDriver if registry_name == "inference" else text.resolveTextualReportDriver
    target.side_effect = ValueError("PRIVATE_MODEL_PATH")
    with pytest.raises(DomainValidationError) as failure:
        service.runInference(reportRow(), MagicMock())
    assert failure.value.code == "model_snapshot_mismatch"
    image.resolveImagePath.assert_not_called()
    driver.runInference.assert_not_called()


def test_nonlegacy_job_without_snapshot_is_permanent_error():
    service, image, _, _, _ = setupInference()
    with pytest.raises(DomainValidationError):
        service.runInference(reportRow(snapshot=False), MagicMock())
    image.resolveImagePath.assert_not_called()


def test_deadline_returns_while_native_call_is_blocked_and_disables_late_callback():
    service, _, _, _, driver = setupInference(inference_timeout_seconds=.03)
    release, exited, callback = threading.Event(), threading.Event(), MagicMock()

    def blocked(dto, *, on_heatmap_start):
        try:
            release.wait(3)
            on_heatmap_start()
            return predictionResult()
        finally:
            exited.set()

    driver.runInference.side_effect = blocked
    start = time.monotonic()
    try:
        with pytest.raises(TimeoutError):
            service.runInference(reportRow(), callback)
        assert time.monotonic() - start < 1
        assert not exited.is_set()
        assert service.requiresWorkerRestart() is True
        with pytest.raises(InfrastructureError) as failure:
            service.runInference(reportRow(), callback)
        assert failure.value.code == "inference_runtime_quarantined"
    finally:
        release.set()
    assert exited.wait(2)
    callback.assert_not_called()


def test_lost_lease_in_stage_callback_prevents_heatmap_and_propagates_safely():
    service, _, _, _, driver = setupInference()
    callback = MagicMock(side_effect=InfrastructureError("execution_lease_lost", "Ownership changed"))
    with pytest.raises(InfrastructureError) as failure:
        service.runInference(reportRow(), callback)
    assert failure.value.code == "execution_lease_lost"


@pytest.mark.parametrize("error,expected", [
    (FileNotFoundError("private"), DomainValidationError),
    (ValueError("image_invalid", "private"), DomainValidationError),
    (ValueError("model_output_invalid", "private"), DomainValidationError),
    (ConnectionError("private"), InfrastructureError),
    (RuntimeError("private"), InfrastructureError),
    (TimeoutError("private"), TimeoutError),
])
def test_driver_errors_are_classified_without_leaking_input(error, expected):
    service, _, _, _, driver = setupInference()
    driver.runInference.side_effect = error
    with pytest.raises(expected) as failure:
        service.runInference(reportRow(), MagicMock())
    assert "private" not in str(failure.value)


def test_invalid_heatmap_target_or_missing_original_rejected():
    service, _, _, _, driver = setupInference()
    result = predictionResult()
    result.input_image_base64 = None
    driver.runInference.side_effect = lambda dto, **kw: result
    with pytest.raises(DomainValidationError) as failure:
        service.runInference(reportRow(), MagicMock())
    assert failure.value.code == "image_invalid"


@pytest.mark.parametrize("changed", ["json_bytes", "weights", "text_provider"])
def test_restart_rejects_old_job_and_executes_new_snapshot(changed):
    class SyntheticLoadedInference(LoadedInference):
        def runInference(self, dto, *, on_heatmap_start):
            self.calls += 1
            on_heatmap_start()
            result = predictionResult()
            result.model_snapshot = dto.model_snapshot
            return result

    old_model = modelSnapshot()
    old_text = textualSnapshot()
    row = reportRow()
    row.model_snapshot = {**old_model, "textual_config": old_text}

    new_model = modelSnapshot(raw=b"synthetic changed JSON bytes") if changed == "json_bytes" else modelSnapshot()
    if changed == "weights":
        new_model["checkpoint_hash"] = "f" * 64
    new_text = textualSnapshot("gemini" if changed == "text_provider" else "ollama")
    loaded = SyntheticLoadedInference(new_model)
    inference = ImpleLoadedInferenceRegistryDriver({"synthetic-v1": loaded})
    text = ImpleLoadedTextualReportRegistryDriver({"v2": LoadedText(new_text)})
    image = MagicMock()
    image.resolveImagePath.return_value = ImagePathDriverDTO("synthetic-image", True, "available")
    service = RunHistopathologyInferenceService(image, inference, text)
    callback = MagicMock()

    with pytest.raises(DomainValidationError) as failure:
        service.runInference(row, callback)
    assert failure.value.code == "model_snapshot_mismatch"
    image.resolveImagePath.assert_not_called()
    callback.assert_not_called()
    assert loaded.calls == 0

    row.model_snapshot = {**inference.getModelSnapshot("synthetic-v1"),
                          "textual_config": text.getTextualSnapshot("v2")}
    result = service.runInference(row, callback)
    assert result.classification == "a"
    assert loaded.calls == 1
    image.resolveImagePath.assert_called_once()
    callback.assert_called_once()
