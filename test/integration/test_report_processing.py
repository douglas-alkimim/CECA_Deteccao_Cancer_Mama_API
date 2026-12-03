"""Controller/services with real short PostgreSQL transactions, synthetic drivers."""
from unittest.mock import MagicMock

import pytest
from sqlalchemy import text

from src.controllers.ProcessHistopathologyReportController import ProcessHistopathologyReportController
from src.drivers.ImpleLoadedInferenceRegistryDriver import ImpleLoadedInferenceRegistryDriver
from src.drivers.ImpleMockInferenceDriver import ImpleMockInferenceDriver
from src.drivers.InterInferenceDriver import InterInferenceDriver
from src.dto.ImagePathDriverDTO import ImagePathDriverDTO
from src.dto.ProcessHistopathologyReportJobDTO import ProcessHistopathologyReportJobDTO
from src.errors.InfrastructureError import InfrastructureError
from src.services.ProcessHistopathologyReportService import ProcessHistopathologyReportService
from src.services.RunHistopathologyInferenceService import RunHistopathologyInferenceService
from src.services.GenerateHistopathologyTextService import GenerateHistopathologyTextService
from src.services.CompleteHistopathologyReportService import CompleteHistopathologyReportService
from test.drivers.test_ImplePostgresHistopathologyReportDriver import URL, database, repository, createReport, read, acquire
from test.drivers.test_AbstrPostgresReportExecutionDriver import expire
from test.services.processing_fixtures import textualRegistry
from test.services.processing_fixtures import predictionResult, syntheticSnapshot

pytestmark = pytest.mark.skipif(not URL, reason="explicit disposable report execution PostgreSQL URL required")


def buildPipeline(repository, tmp_path, *, state="available", inference_timeout_seconds=300, **options):
    driver, engine = repository
    image_path = tmp_path / "synthetic-image.bin"
    image_path.write_bytes(b"synthetic-image-fixture")
    source, queue = MagicMock(), MagicMock()

    def resolve(dto):
        with engine.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() "
                                     "AND state='idle in transaction'")).scalar_one() == 0
        return ImagePathDriverDTO(str(image_path), state == "available", state)

    source.resolveImagePath.side_effect = resolve
    loaded = ImpleLoadedInferenceRegistryDriver({"v0": ImpleMockInferenceDriver()})
    textual = textualRegistry()
    execution = ProcessHistopathologyReportService(driver, driver, queue, worker_id="synthetic-worker", **options)
    controller = ProcessHistopathologyReportController(execution,
        RunHistopathologyInferenceService(source, loaded, textual, inference_timeout_seconds=inference_timeout_seconds), GenerateHistopathologyTextService(textual),
        CompleteHistopathologyReportService(driver))
    return controller, queue, source


def test_real_pipeline_completes_legacy_atomically_and_duplicate_does_not_rerun(repository, tmp_path):
    driver, engine = repository
    controller, queue, source = buildPipeline(repository, tmp_path)
    report_id = createReport(driver)
    job = ProcessHistopathologyReportJobDTO(str(report_id))
    controller.execute(job)
    result = read(driver, report_id)
    assert result.status == "finish" and result.classification == "cancer"
    assert result.payload["input_image_base64"] and result.heatmap_base64
    assert result.report_generation["provider_effective"] == "template"
    assert "private-context-sentinel" not in result.report
    assert result.class_scores is None and result.model_snapshot is None
    controller.execute(job)
    source.resolveImagePath.assert_called_once()
    queue.scheduleProcessReportJob.assert_not_called()
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM inference_results")).scalar_one() == 1
        assert conn.execute(text("SELECT count(*) FROM report_attempts")).scalar_one() == 1
        statuses = conn.execute(text("SELECT details->>'status' FROM audit_logs WHERE action='laudo.stage_changed' ORDER BY created_at")).scalars().all()
        assert statuses == ["running_inference", "generating_heatmap", "generating_report", "persisting_results"]
        assert result.attempt_count == 1


def test_transient_source_failure_reexecutes_after_persisted_backoff(repository, tmp_path):
    driver, engine = repository
    controller, queue, source = buildPipeline(repository, tmp_path, state="unavailable", retry_base_seconds=1)
    report_id = createReport(driver)
    job = ProcessHistopathologyReportJobDTO(str(report_id))
    controller.execute(job)
    result = read(driver, report_id)
    assert result.status == "proc" and result.attempt_count == 1 and result.finished_at is None
    queue.scheduleProcessReportJob.assert_called_once_with(job, 1)
    with engine.begin() as conn:
        conn.execute(text("UPDATE histopathology_reports SET next_attempt_at=clock_timestamp()-interval '1 second' WHERE id=:id"),
                     {"id": str(report_id)})
    recovery, _, _ = buildPipeline(repository, tmp_path)
    recovery.execute(job)
    result = read(driver, report_id)
    assert result.status == "finish" and result.attempt_count == 2
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM inference_results")).scalar_one() == 1


@pytest.mark.parametrize("active", [False, True])
def test_sole_redelivery_after_crash_is_scheduled_and_expired_lease_recovers(repository, tmp_path, active):
    driver, engine = repository
    controller, queue, source = buildPipeline(repository, tmp_path)
    report_id = createReport(driver)
    old = acquire(driver, report_id).lease
    job = ProcessHistopathologyReportJobDTO(str(report_id))
    if active:
        controller.execute(job)
        queue.scheduleProcessReportJob.assert_called_once()
        source.resolveImagePath.assert_not_called()
        assert read(driver, report_id).attempt_count == 1
    expire(engine, report_id)
    controller.execute(job)
    result = read(driver, report_id)
    assert result.status == "finish" and result.attempt_count == 2
    assert result.attempt_id is None


def test_failure_to_publish_retry_preserves_original_delivery_for_recovery(repository, tmp_path):
    driver, engine = repository
    controller, queue, _ = buildPipeline(repository, tmp_path, state="unavailable")
    queue.scheduleProcessReportJob.side_effect = RuntimeError("PRIVATE_BROKER")
    report_id = createReport(driver)
    job = ProcessHistopathologyReportJobDTO(str(report_id))
    with pytest.raises(InfrastructureError):
        controller.execute(job)
    result = read(driver, report_id)
    assert result.status == "proc" and result.next_retry_at is not None
    assert result.attempt_id is None and result.attempt_count == 1
    queue.scheduleProcessReportJob.side_effect = None
    controller.execute(job)
    assert queue.scheduleProcessReportJob.call_count == 2
    assert read(driver, report_id).attempt_count == 1


def test_image_disappeared_after_creation_becomes_terminal_without_retry(repository, tmp_path):
    driver, engine = repository
    controller, queue, _ = buildPipeline(repository, tmp_path, state="missing")
    report_id = createReport(driver)
    controller.execute(ProcessHistopathologyReportJobDTO(str(report_id)))
    result = read(driver, report_id)
    assert result.status == "err_image" and result.finished_at is not None
    assert result.error_code == "image_not_found"
    queue.scheduleProcessReportJob.assert_not_called()


def test_changed_snapshot_fails_without_fetching_image(repository, tmp_path):
    driver, engine = repository
    controller, queue, source = buildPipeline(repository, tmp_path)
    report_id = createReport(driver, snapshot={"pre_diagnosis_version": "changed"})
    controller.execute(ProcessHistopathologyReportJobDTO(str(report_id)))
    assert read(driver, report_id).status == "err_model"
    source.resolveImagePath.assert_not_called()
    queue.scheduleProcessReportJob.assert_not_called()


def test_last_attempt_transient_failure_becomes_terminal(repository, tmp_path):
    driver, engine = repository
    controller, queue, _ = buildPipeline(repository, tmp_path, state="unavailable", max_attempts=1)
    report_id = createReport(driver)
    controller.execute(ProcessHistopathologyReportJobDTO(str(report_id)))
    result = read(driver, report_id)
    assert result.status == "err_internal" and result.attempt_count == 1
    queue.scheduleProcessReportJob.assert_not_called()


def test_v2_pipeline_persists_frozen_snapshot_scores_and_structured_text(repository, tmp_path):
    from src.dto.InsertHistopathologyReportRepositoryDTO import InsertHistopathologyReportRepositoryDTO
    from uuid import uuid4
    driver, engine = repository
    textual = textualRegistry()
    snapshot = {**syntheticSnapshot(), "textual_config": textual.getTextualSnapshot("v2")}

    class SyntheticClassifier(InterInferenceDriver):
        def getModelSnapshot(self):
            return syntheticSnapshot()

        def runInference(self, dto, *, on_heatmap_start=None):
            assert dto.patient_context is None
            with engine.connect() as conn:
                assert conn.execute(text("SELECT status FROM histopathology_reports")).scalar_one() == "running_inference"
                assert conn.execute(text("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() "
                                         "AND state='idle in transaction'")).scalar_one() == 0
            on_heatmap_start()
            with engine.connect() as conn:
                assert conn.execute(text("SELECT status FROM histopathology_reports")).scalar_one() == "generating_heatmap"
            return predictionResult()

    source, queue = MagicMock(), MagicMock()
    source.resolveImagePath.return_value = ImagePathDriverDTO("synthetic-unused", True, "available")
    loaded = ImpleLoadedInferenceRegistryDriver({"synthetic-v1": SyntheticClassifier()})
    controller = ProcessHistopathologyReportController(
        ProcessHistopathologyReportService(driver, driver, queue, worker_id="synthetic-worker"),
        RunHistopathologyInferenceService(source, loaded, textual), GenerateHistopathologyTextService(textual),
        CompleteHistopathologyReportService(driver))
    report_id = uuid4()
    driver.insertReport(InsertHistopathologyReportRepositoryDTO(report_id, "22222222-2222-4222-8222-222222222222", 1, "proc", {},
        {"sentinel": "PRIVATE_CONTEXT"}, {"pre_diagnosis_version": "synthetic-v1", "llm_version": "v2"}, "default", snapshot))
    assert driver.confirmReportPublication(report_id)
    controller.execute(ProcessHistopathologyReportJobDTO(str(report_id)))
    result = read(driver, report_id)
    assert result.status == "finish"
    assert result.model_snapshot == snapshot
    assert result.class_scores == {"a": .8, "b": .2}
    assert result.binary_classification == "benigno" and result.classification_label == "Classe A"
    assert result.heatmap_base64 is None and result.heatmap_features["status"] == "unavailable"
    assert "Classe principal: Classe A (a)." in result.report
    assert "PRIVATE_" not in result.report
    assert result.report_generation["config_hash"] == snapshot["textual_config"]["config_hash"]


def test_creation_publication_observes_committed_snapshot_and_queue_failure_is_terminal(repository):
    from src.services.CreateHistopathologyReportService import CreateHistopathologyReportService
    from test.services.test_CreateHistopathologyReportService import setupCreation
    driver, engine = repository
    _, dto, _, queue, source, registry = setupCreation()

    def publish(job):
        with engine.connect() as conn:
            stored = conn.execute(text("SELECT status,model_snapshot,correlation_id FROM histopathology_reports WHERE id=:id"),
                                  {"id": job.laudo_id}).mappings().one()
            assert stored["status"] == "proc" and stored["model_snapshot"]["textual_config"]["llm_version"] == "v2"
            assert stored["correlation_id"] == "PRIVATE_CORRELATION"
        assert job.toDict() == {"laudo_id": job.laudo_id}
        raise ConnectionError("PRIVATE_BROKER")

    queue.publishProcessReportJob.side_effect = publish
    with pytest.raises(InfrastructureError) as failure:
        CreateHistopathologyReportService(driver, queue, source, registry).createReport(dto)
    assert failure.value.code == "queue_publish_failed"
    job = queue.publishProcessReportJob.call_args.args[0]
    from uuid import UUID
    stored = read(driver, UUID(job.laudo_id))
    assert stored.status == "err_internal" and stored.finished_at is not None
    assert stored.error_code == "queue_publish_failed"
    assert "PRIVATE_BROKER" not in stored.error_message


def test_blocked_attempt_deadline_releases_lease_and_late_work_cannot_finish(repository, tmp_path):
    import threading
    driver, engine = repository
    controller, queue, source = buildPipeline(repository, tmp_path, inference_timeout_seconds=.03)
    release, done = threading.Event(), threading.Event()

    def blocked(dto):
        try:
            release.wait(3)
            return ImagePathDriverDTO("synthetic-unused", True, "available")
        finally:
            done.set()

    source.resolveImagePath.side_effect = blocked
    report_id = createReport(driver)
    job = ProcessHistopathologyReportJobDTO(str(report_id))
    try:
        controller.execute(job)
        result = read(driver, report_id)
        assert result.status == "proc" and result.attempt_id is None
        assert result.next_retry_at is not None
        assert controller.requiresWorkerRestart() is True
        queue.scheduleProcessReportJob.assert_called_once_with(job, 30)
    finally:
        release.set()
    assert done.wait(2)
    assert read(driver, report_id).status == "proc"
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM inference_results")).scalar_one() == 0
