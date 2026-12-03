import time
import sys
import threading
from contextlib import nullcontext

from src.dto.ProcessHistopathologyReportJobDTO import ProcessHistopathologyReportJobDTO
from src.services.ProcessHistopathologyReportService import (
    ProcessHistopathologyReportService,
)
from src.services.RunHistopathologyInferenceService import RunHistopathologyInferenceService
from src.services.GenerateHistopathologyTextService import GenerateHistopathologyTextService
from src.services.CompleteHistopathologyReportService import CompleteHistopathologyReportService
from src.services.ProcessingTelemetryService import ProcessingTelemetryService


class ProcessHistopathologyReportController:
    def __init__(self, service: ProcessHistopathologyReportService,
                 inference_service: RunHistopathologyInferenceService,
                 textual_service: GenerateHistopathologyTextService,
                 completion_service: CompleteHistopathologyReportService,
                 telemetry_service: ProcessingTelemetryService | None = None, *, tracing=None) -> None:
        self._service = service
        self._inference_service = inference_service
        self._textual_service = textual_service
        self._completion_service = completion_service
        self._telemetry_service = telemetry_service
        self._tracing = tracing

    def _span(self, name, *, parent=None):
        return self._tracing.span(name, parent=parent) if self._tracing else nullcontext(None)

    def _observe(self, method, *args):
        if self._telemetry_service is not None:
            try:
                getattr(self._telemetry_service, method)(*args)
            except Exception:
                pass  # Observations cannot change retry, ACK or clinical results.

    def requiresWorkerRestart(self) -> bool:
        return self._inference_service.requiresWorkerRestart()

    def execute(self, dto: ProcessHistopathologyReportJobDTO) -> None:
        parent = self._service.getTraceContext(dto) if self._tracing else None
        with self._span("worker.process", parent=parent):
            self._execute(dto)

    def _execute(self, dto: ProcessHistopathologyReportJobDTO) -> None:
        with self._span("worker.acquire"):
            outcome = self._service.acquireJob(dto)
        if outcome.status != "acquired":
            return
        lease = outcome.lease
        started = time.monotonic()
        try:
            with self._service.keepLease(lease):
                row = self._service.getReport(lease)
                self._observe("processingStarted", row, lease)
                self._service.changeStage(lease, "running_inference")
                self._observe("stageChanged", row, lease, "proc", "running_inference")
                inference_started = time.monotonic()
                heatmap_started = None
                heatmap_lock = threading.Lock()
                heatmap_span = None
                heatmap_closed = False

                def heatmapStart():
                    nonlocal heatmap_started, heatmap_span
                    self._service.changeStage(lease, "generating_heatmap")
                    heatmap_started = time.monotonic()
                    self._observe("stageChanged", row, lease, "running_inference", "generating_heatmap")
                    with heatmap_lock:
                        if self._tracing and not heatmap_closed:
                            heatmap_span = self._tracing.detachedSpan("worker.heatmap", parent=inference_context)
                            heatmap_span.__enter__()

                with self._span("worker.inference") as inference_context:
                    try:
                        prediction = self._inference_service.runInference(row, heatmapStart)
                    finally:
                        with heatmap_lock:
                            heatmap_closed = True
                            current_span = heatmap_span
                        if current_span is not None:
                            current_span.__exit__(*sys.exc_info())
                inference_finished = time.monotonic()
                self._observe("inferenceFinished", row, lease, prediction,
                    ((heatmap_started or inference_finished) - inference_started) * 1000,
                    (inference_finished - heatmap_started) * 1000 if heatmap_started is not None else None)
                self._service.changeStage(lease, "generating_report")
                self._observe("stageChanged", row, lease, "generating_heatmap", "generating_report")
                textual_started = time.monotonic()
                with self._span("worker.text"):
                    textual = self._textual_service.generateText(row, prediction)
                self._observe("reportGenerated", row, lease, textual, (time.monotonic() - textual_started) * 1000)
                self._service.changeStage(lease, "persisting_results")
                self._observe("stageChanged", row, lease, "generating_report", "persisting_results")
                with self._span("worker.persist"):
                    self._completion_service.completeReport(lease, row, prediction, textual)
                self._observe("processingFinished", row, lease, (time.monotonic() - started) * 1000)
        except Exception as error:
            with self._span("worker.failure"):
                self._service.handleFailure(lease, error)
