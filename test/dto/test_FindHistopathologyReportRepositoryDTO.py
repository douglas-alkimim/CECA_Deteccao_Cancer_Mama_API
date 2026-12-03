from uuid import UUID

from src.dto.FindHistopathologyReportRepositoryDTO import FindHistopathologyReportRepositoryDTO


def test_repository_lookup_retains_typed_report_uuid():
    report_id = UUID("46e9ee50-80c8-4a80-a93c-d5c6957ecee6")
    dto = FindHistopathologyReportRepositoryDTO(report_id)

    assert dto.laudo_id is report_id
    assert isinstance(dto.laudo_id, UUID)
