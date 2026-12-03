from contextlib import nullcontext
from unittest.mock import MagicMock

import pytest

from src.controllers.ProcessHistopathologyReportController import ProcessHistopathologyReportController
from src.dto.AcquireReportExecutionResultDriverDTO import AcquireReportExecutionResultDriverDTO
from src.dto.ProcessHistopathologyReportJobDTO import ProcessHistopathologyReportJobDTO
from src.errors.InfrastructureError import InfrastructureError
from test.services.processing_fixtures import leaseFor, predictionResult, reportRow


def setupController():
    execution, inference, text, completion = (MagicMock() for _ in range(4))
    row, prediction = reportRow(), predictionResult()
    lease = leaseFor(row)
    execution.acquireJob.return_value = AcquireReportExecutionResultDriverDTO(row.id, "acquired", row.created_at, lease=lease)
    execution.keepLease.return_value = nullcontext()
    execution.getReport.return_value = row
    events = []
    execution.changeStage.side_effect = lambda lease, status: events.append(status)

    def infer(row, callback):
        events.append("classification_work")
        callback()
        events.append("heatmap_work")
        return prediction

    inference.runInference.side_effect = infer
    text.generateText.side_effect = lambda *args: events.append("text_work") or MagicMock()
    completion.completeReport.side_effect = lambda *args: events.append("atomic_commit")
    controller = ProcessHistopathologyReportController(execution, inference, text, completion)
    return controller, execution, inference, text, completion, row, events


def test_controller_orders_stages_before_work_and_finishes_atomically():
    controller, execution, inference, text, completion, row, events = setupController()
    controller.execute(ProcessHistopathologyReportJobDTO(str(row.id)))
    assert events == ["running_inference", "classification_work", "generating_heatmap", "heatmap_work",
                      "generating_report", "text_work", "persisting_results", "atomic_commit"]
    execution.handleFailure.assert_not_called()
    assert completion.completeReport.call_args.args[1] is row


@pytest.mark.parametrize("outcome", ["active", "waiting_retry", "terminal", "not_found", "attempts_exhausted"])
def test_nonacquired_outcome_never_executes_pipeline(outcome):
    controller, execution, inference, text, completion, row, events = setupController()
    execution.acquireJob.return_value = MagicMock(status=outcome)
    controller.execute(ProcessHistopathologyReportJobDTO(str(row.id)))
    assert events == []
    execution.getReport.assert_not_called()
    inference.runInference.assert_not_called()
    text.generateText.assert_not_called()
    completion.completeReport.assert_not_called()


def test_scheduling_failure_propagates_instead_of_allowing_ack():
    controller, execution, _, _, _, row, _ = setupController()
    execution.acquireJob.side_effect = InfrastructureError("queue_publish_failed", "safe")
    with pytest.raises(InfrastructureError):
        controller.execute(ProcessHistopathologyReportJobDTO(str(row.id)))
    execution.handleFailure.assert_not_called()


@pytest.mark.parametrize("stage", ["inference", "text", "completion"])
def test_stage_failure_is_delegated_to_persistent_retry_policy(stage):
    controller, execution, inference, text, completion, row, _ = setupController()
    error = RuntimeError("PRIVATE_INTERNAL")
    target = {"inference": inference.runInference, "text": text.generateText, "completion": completion.completeReport}[stage]
    target.side_effect = error
    controller.execute(ProcessHistopathologyReportJobDTO(str(row.id)))
    assert execution.handleFailure.call_args.args[1] is error


def test_failed_retry_scheduling_is_not_swallowed():
    controller, execution, inference, _, _, row, _ = setupController()
    inference.runInference.side_effect = TimeoutError()
    execution.handleFailure.side_effect = InfrastructureError("queue_publish_failed", "safe")
    with pytest.raises(InfrastructureError):
        controller.execute(ProcessHistopathologyReportJobDTO(str(row.id)))


@pytest.mark.parametrize("commit_fails", [False, True])
def test_telemetry_follows_cas_and_commit_and_never_claims_failed_conclusion(commit_fails):
    controller, execution, inference, textual, completion, row, events = setupController()
    observed = []
    telemetry = MagicMock()
    telemetry.stageChanged.side_effect = lambda row, lease, previous, status: observed.append(status)
    telemetry.processingFinished.side_effect = lambda *args: observed.append("finished_after_commit")
    controller._telemetry_service = telemetry
    if commit_fails:
        completion.completeReport.side_effect = RuntimeError("PRIVATE_SQL")
    else:
        completion.completeReport.side_effect = lambda *args: observed.append("commit")
    controller.execute(ProcessHistopathologyReportJobDTO(str(row.id)))
    assert observed[:4] == ["running_inference", "generating_heatmap", "generating_report", "persisting_results"]
    assert ("finished_after_commit" in observed) is not commit_fails
    if not commit_fails:
        assert observed[-2:] == ["commit", "finished_after_commit"]
    assert telemetry.inferenceFinished.call_args.args[-2] >= 0
    assert telemetry.inferenceFinished.call_args.args[-1] >= 0


def test_failed_telemetry_service_cannot_trigger_retry_or_skip_completion():
    controller, execution, _, _, completion, row, _ = setupController()
    telemetry = MagicMock()
    for name in ("processingStarted", "stageChanged", "inferenceFinished", "reportGenerated", "processingFinished"):
        getattr(telemetry, name).side_effect = RuntimeError("PRIVATE_COLLECTOR")
    controller._telemetry_service = telemetry
    controller.execute(ProcessHistopathologyReportJobDTO(str(row.id)))
    completion.completeReport.assert_called_once()
    execution.handleFailure.assert_not_called()
