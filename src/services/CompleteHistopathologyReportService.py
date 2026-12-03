"""Build the one atomic conclusion; no external work is performed here."""
import copy
from uuid import uuid4

from src.drivers.InterReportExecutionDriver import InterReportExecutionDriver
from src.dto.CompleteReportExecutionRepositoryDTO import CompleteReportExecutionRepositoryDTO
from src.dto.InsertInferenceResultRepositoryDTO import InsertInferenceResultRepositoryDTO
from src.dto.HistopathologyReportRepositoryResultDTO import HistopathologyReportRepositoryResultDTO
from src.dto.PredictionResultDriverDTO import PredictionResultDriverDTO
from src.dto.ReportExecutionLeaseDriverDTO import ReportExecutionLeaseDriverDTO
from src.dto.TextualReportDriverDTO import TextualReportDriverDTO
from src.dto.UpdateHistopathologyReportResultRepositoryDTO import UpdateHistopathologyReportResultRepositoryDTO
from src.errors.InfrastructureError import InfrastructureError


class CompleteHistopathologyReportService:
    def __init__(self, execution_driver: InterReportExecutionDriver) -> None:
        self._execution_driver = execution_driver

    def completeReport(self, lease: ReportExecutionLeaseDriverDTO, row: HistopathologyReportRepositoryResultDTO,
                       prediction: PredictionResultDriverDTO, textual: TextualReportDriverDTO) -> None:
        result = UpdateHistopathologyReportResultRepositoryDTO(
            laudo_id=lease.laudo_id, attempt_id=lease.attempt_id,
            classification=prediction.classification, confidence=prediction.confidence,
            heatmap_base64=prediction.heatmap_base64, input_image_base64=prediction.input_image_base64,
            report=textual.report_text, status="finish",
            classification_label=prediction.classification_label, binary_classification=prediction.binary_classification,
            class_scores=copy.deepcopy(prediction.class_scores), binary_scores=copy.deepcopy(prediction.binary_scores),
            heatmap_features=copy.deepcopy(prediction.heatmap_features), model_snapshot=copy.deepcopy(row.model_snapshot),
            report_generation=textual.report_generation.model_dump(mode="json"),
            route=prediction.route, final_class=prediction.final_class,
            branch_scores=copy.deepcopy(prediction.branch_scores),
            binary_heatmap_base64=prediction.binary_heatmap_base64,
            binary_heatmap_features=copy.deepcopy(prediction.binary_heatmap_features),
            bundle_id=prediction.bundle_id,
        )
        duration_ms = prediction.metadata.get("inference_duration_ms", 0)
        inference_metadata = {"synthetic": prediction.metadata.get("synthetic", False)}
        if prediction.bundle_id is not None:
            inference_metadata["bundle_id"] = prediction.bundle_id
        inference = InsertInferenceResultRepositoryDTO(
            id=uuid4(), report_id=lease.laudo_id, attempt_id=lease.attempt_id,
            model_version=row.model_versions["pre_diagnosis_version"], classification=prediction.classification,
            confidence=prediction.confidence, inference_duration_ms=duration_ms,
            metadata=inference_metadata,
        )
        if not self._execution_driver.completeReport(CompleteReportExecutionRepositoryDTO(
            attempt_id=lease.attempt_id, result=result, inference=inference,
        )):
            raise InfrastructureError("execution_lease_lost", "Execution ownership changed")
