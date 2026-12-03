from uuid import uuid4

from src.dto.UpdateHistopathologyReportStatusRepositoryDTO import UpdateHistopathologyReportStatusRepositoryDTO


def test_status_can_bind_real_stage_to_attempt_without_breaking_old_call():
    dto = UpdateHistopathologyReportStatusRepositoryDTO(uuid4(), "generating_report")
    assert dto.attempt_id is None
    attempt = uuid4()
    assert UpdateHistopathologyReportStatusRepositoryDTO(dto.laudo_id, dto.status, attempt).attempt_id == attempt
