from src.controllers.GetHistopathologyReportController import (
    GetHistopathologyReportController,
)
from src.dto.AuthContextDTO import AuthContextDTO
from src.dto.HistopathologyReportResponseViewDTO import (
    HistopathologyReportResponseViewDTO,
)


class GetHistopathologyReportView:
    def __init__(self, controller: GetHistopathologyReportController) -> None:
        self._controller = controller

    def get(
        self, laudo_id: str, auth: AuthContextDTO
    ) -> tuple[int, dict]:
        result = self._controller.execute(laudo_id, auth.owner_id)
        response = HistopathologyReportResponseViewDTO(
            laudo_id=result.laudo_id,
            status=result.status,
            classification=result.classification,
            confidence=result.confidence,
            heatmap_base64=result.heatmap_base64,
            input_image_base64=result.input_image_base64,
            report=result.report,
            model=result.model_versions,
            format=result.format,
            created_at=result.created_at,
            finished_at=result.finished_at,
            error=result.error,
            classification_label=result.classification_label,
            binary_classification=result.binary_classification,
            class_scores=result.class_scores,
            binary_scores=result.binary_scores,
            heatmap_features=result.heatmap_features,
            report_generation=result.report_generation,
            route=result.route,
            final_class=result.final_class,
            branch_scores=result.branch_scores,
            binary_heatmap_base64=result.binary_heatmap_base64,
            binary_heatmap_features=result.binary_heatmap_features,
            bundle_id=result.bundle_id,
        )
        status_code = 202 if result.status == "proc" else 200
        if result.status in {
            "running_inference",
            "generating_heatmap",
            "generating_report",
            "persisting_results",
        }:
            status_code = 202
        return status_code, response.toDict()
