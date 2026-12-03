from uuid import uuid4

from src.dto.UpdateHistopathologyReportErrorRepositoryDTO import UpdateHistopathologyReportErrorRepositoryDTO


def test_terminal_error_can_be_guarded_by_attempt():
    dto = UpdateHistopathologyReportErrorRepositoryDTO(uuid4(), "err_image", "image_not_found", "Image not available")
    assert dto.attempt_id is None
    dto.attempt_id = uuid4()
    assert dto.error_code == "image_not_found" and dto.attempt_id is not None
