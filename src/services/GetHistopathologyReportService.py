import re
from uuid import UUID

from pydantic import ValidationError

from src.dto.FindHistopathologyReportRepositoryDTO import (
    FindHistopathologyReportRepositoryDTO,
)
from src.dto.GetHistopathologyReportServiceDTO import GetHistopathologyReportServiceDTO
from src.dto.HistopathologyReportResponseServiceDTO import (
    HistopathologyReportResponseServiceDTO,
)
from src.dto.InsertAuditLogRepositoryDTO import InsertAuditLogRepositoryDTO
from src.dto.HeatmapFeaturesDriverDTO import HeatmapFeaturesDriverDTO
from src.dto.ReportGenerationResponseDTO import ReportGenerationResponseDTO
from src.drivers.InterHistopathologyReportDriver import InterHistopathologyReportDriver
from src.errors.AuthorizationError import AuthorizationError
from src.errors.DomainValidationError import DomainValidationError
from src.errors.NotFoundError import NotFoundError
from src.models.HistopathologyReportModel import HistopathologyReportModel


class GetHistopathologyReportService:
    def __init__(self, report_driver: InterHistopathologyReportDriver) -> None:
        self._report_driver = report_driver

    def getReport(
        self, dto: GetHistopathologyReportServiceDTO
    ) -> HistopathologyReportResponseServiceDTO:
        try:
            laudo_uuid = UUID(dto.laudo_id)
        except (ValueError, TypeError, AttributeError) as exc:
            raise DomainValidationError("invalid_payload", "Invalid laudo_id") from exc

        row = self._report_driver.findReport(
            FindHistopathologyReportRepositoryDTO(laudo_id=laudo_uuid)
        )
        if row is None:
            raise NotFoundError("report_not_found", "Report not found")
        if row.owner_id != dto.owner_id:
            raise AuthorizationError("forbidden", "Access denied")

        model = HistopathologyReportModel(
            id=row.id,
            owner_id=row.owner_id,
            image_id=row.image_id,
            status=row.status,
            classification=row.classification,
            confidence=row.confidence,
            report=row.report,
            heatmap_base64=row.heatmap_base64,
            payload=row.payload,
            patient_context=row.patient_context,
            model_versions=row.model_versions,
            format=row.format,
            error_code=row.error_code,
            error_message=row.error_message,
            created_at=row.created_at,
            updated_at=row.updated_at,
            finished_at=row.finished_at,
        )

        self._report_driver.insertAuditLog(
            InsertAuditLogRepositoryDTO(
                actor_user_id=dto.owner_id,
                action="report.get",
                target_type="report",
                target_id=str(model.id),
            )
        )

        error = None
        if model.error_code:
            error = {
                "code": (model.error_code if re.fullmatch(r"[a-z][a-z0-9_]{0,127}", model.error_code) else "internal_error"),
                "message": "Report processing failed",
                "details": {},
            }

        return HistopathologyReportResponseServiceDTO(
            laudo_id=str(model.id),
            status=model.status,
            classification=model.classification,
            confidence=model.confidence,
            heatmap_base64=model.heatmap_base64,
            input_image_base64=(model.payload or {}).get("input_image_base64"),
            report=model.report,
            model_versions=(
                {key: model.model_versions[key] for key in ("llm_version", "pre_diagnosis_version") if key in model.model_versions}
                if model.model_versions is not None else None
            ),
            format=model.format,
            created_at=model.created_at.isoformat() if model.created_at else None,
            finished_at=model.finished_at.isoformat() if model.finished_at else None,
            error=error,
            classification_label=row.classification_label,
            binary_classification=row.binary_classification,
            class_scores=row.class_scores,
            binary_scores=row.binary_scores,
            heatmap_features=self._publicHeatmapFeatures(row.heatmap_features),
            report_generation=ReportGenerationResponseDTO.fromPersisted(row.report_generation),
            route=row.route,
            final_class=row.final_class,
            branch_scores=row.branch_scores,
            binary_heatmap_base64=row.binary_heatmap_base64,
            binary_heatmap_features=self._publicHeatmapFeatures(row.binary_heatmap_features),
            bundle_id=row.bundle_id,
        )

    @staticmethod
    def _publicHeatmapFeatures(value: dict | None) -> dict | None:
        if not isinstance(value, dict):
            return None
        public = {key: value[key] for key in HeatmapFeaturesDriverDTO.model_fields if key in value}
        quadrants = public.get("quadrant_activation_share")
        if isinstance(quadrants, dict):
            public["quadrant_activation_share"] = {
                key: quadrants[key]
                for key in ("upper_left", "upper_right", "lower_left", "lower_right")
                if key in quadrants
            }
        try:
            return HeatmapFeaturesDriverDTO.model_validate(public).model_dump(mode="json")
        except ValidationError:
            return None
