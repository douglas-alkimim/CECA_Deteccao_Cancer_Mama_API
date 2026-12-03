from unittest.mock import MagicMock

import pytest

from src.dto.GetHistopathologyReportServiceDTO import GetHistopathologyReportServiceDTO
from src.errors.AuthorizationError import AuthorizationError
from src.errors.NotFoundError import NotFoundError
from src.services.GetHistopathologyReportStatusService import GetHistopathologyReportStatusService
from test.services.processing_fixtures import reportRow


@pytest.mark.parametrize("status", ["proc", "running_inference", "generating_heatmap", "generating_report", "persisting_results",
                                   "finish", "err_internal", "err_model", "err_timeout", "err_image"])
def test_status_reports_real_stage_without_fabricating_percentage(status):
    row = reportRow()
    row.status = status
    repository = MagicMock()
    repository.findReport.return_value = row
    result = GetHistopathologyReportStatusService(repository).getStatus(GetHistopathologyReportServiceDTO(
        laudo_id=str(row.id), owner_id=row.owner_id))
    assert result.status == result.stage == status
    assert result.progress is None


@pytest.mark.parametrize("missing", [True, False])
def test_status_preserves_ownership_and_not_found(missing):
    row = reportRow()
    repository = MagicMock()
    repository.findReport.return_value = None if missing else row
    with pytest.raises(NotFoundError if missing else AuthorizationError):
        GetHistopathologyReportStatusService(repository).getStatus(GetHistopathologyReportServiceDTO(
            laudo_id=str(row.id), owner_id="another-owner"))
    repository.insertAuditLog.assert_not_called()
