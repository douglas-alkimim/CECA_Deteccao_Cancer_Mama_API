from uuid import UUID

from src.dto.FindHistopathologyReportRepositoryDTO import (
    FindHistopathologyReportRepositoryDTO,
)
from src.dto.GetHistopathologyReportServiceDTO import GetHistopathologyReportServiceDTO
from src.dto.HistopathologyReportStatusServiceDTO import (
    HistopathologyReportStatusServiceDTO,
)
from src.dto.InsertAuditLogRepositoryDTO import InsertAuditLogRepositoryDTO
from src.drivers.InterHistopathologyReportDriver import InterHistopathologyReportDriver
from src.errors.AuthorizationError import AuthorizationError
from src.errors.DomainValidationError import DomainValidationError
from src.errors.NotFoundError import NotFoundError

class GetHistopathologyReportStatusService:
    def __init__(self, report_driver: InterHistopathologyReportDriver) -> None:
        self._report_driver = report_driver

    def getStatus(
        self, dto: GetHistopathologyReportServiceDTO
    ) -> HistopathologyReportStatusServiceDTO:
        try:
            laudo_uuid = UUID(dto.laudo_id)
        except ValueError as exc:
            raise DomainValidationError("invalid_payload", "Invalid laudo_id") from exc

        row = self._report_driver.findReport(
            FindHistopathologyReportRepositoryDTO(laudo_id=laudo_uuid)
        )
        if row is None:
            raise NotFoundError("report_not_found", "Report not found")
        if row.owner_id != dto.owner_id:
            raise AuthorizationError("forbidden", "Access denied")
        self._report_driver.insertAuditLog(
            InsertAuditLogRepositoryDTO(
                actor_user_id=dto.owner_id,
                action="report.status",
                target_type="report",
                target_id=str(row.id),
            )
        )

        return HistopathologyReportStatusServiceDTO(
            laudo_id=str(row.id),
            status=row.status,
            stage=row.status,
            progress=None,
        )
