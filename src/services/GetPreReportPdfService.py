from uuid import UUID

from src.drivers.InterHistopathologyReportDriver import InterHistopathologyReportDriver
from src.drivers.InterPreReportPdfDriver import InterPreReportPdfDriver
from src.dto.FindHistopathologyReportRepositoryDTO import (
    FindHistopathologyReportRepositoryDTO,
)
from src.dto.GeneratePreReportPdfDriverDTO import GeneratePreReportPdfDriverDTO
from src.dto.GetHistopathologyReportServiceDTO import GetHistopathologyReportServiceDTO
from src.dto.InsertAuditLogRepositoryDTO import InsertAuditLogRepositoryDTO
from src.dto.PreReportPdfServiceDTO import PreReportPdfServiceDTO
from src.dto.ReportGenerationResponseDTO import ReportGenerationResponseDTO
from src.errors.AuthorizationError import AuthorizationError
from src.errors.DomainValidationError import DomainValidationError
from src.errors.NotFoundError import NotFoundError


class GetPreReportPdfService:
    def __init__(
        self,
        report_driver: InterHistopathologyReportDriver,
        pdf_driver: InterPreReportPdfDriver,
    ) -> None:
        self._report_driver = report_driver
        self._pdf_driver = pdf_driver

    def getPdf(self, dto: GetHistopathologyReportServiceDTO) -> PreReportPdfServiceDTO:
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
        if row.status != "finish":
            raise DomainValidationError("report_not_ready", "Report is not ready")

        original = (row.payload or {}).get("input_image_base64")
        composite = row.route is not None or row.bundle_id is not None
        if (
            not isinstance(row.classification, str) or not row.classification.strip()
            or not original or not row.heatmap_base64
            or (composite and not row.binary_heatmap_base64)
        ):
            raise DomainValidationError(
                "report_assets_unavailable", "Report content is unavailable"
            )

        try:
            content = self._pdf_driver.generatePdf(
                GeneratePreReportPdfDriverDTO(
                    laudo_id=str(row.id),
                    classification=row.classification,
                    input_image_base64=original,
                    heatmap_base64=row.heatmap_base64,
                    confidence=row.confidence,
                    classification_label=row.classification_label,
                    binary_classification=row.binary_classification,
                    class_scores=row.class_scores,
                    binary_scores=row.binary_scores,
                    report=row.report,
                    report_generation=ReportGenerationResponseDTO.fromPersisted(row.report_generation),
                    route=row.route,
                    final_class=row.final_class,
                    branch_scores=row.branch_scores,
                    binary_heatmap_base64=row.binary_heatmap_base64,
                    binary_heatmap_features=row.binary_heatmap_features,
                    heatmap_features=row.heatmap_features,
                    bundle_id=row.bundle_id,
                )
            )
        except ValueError as exc:
            raise DomainValidationError(
                "report_assets_unavailable", "Report content is unavailable"
            ) from exc

        self._report_driver.insertAuditLog(
            InsertAuditLogRepositoryDTO(
                actor_user_id=dto.owner_id,
                action="report.pdf.download",
                target_type="report",
                target_id=str(row.id),
            )
        )
        return PreReportPdfServiceDTO(
            content=content,
            filename=f"pre-laudo-{row.id}.pdf",
        )
