from dataclasses import asdict
from uuid import uuid4

import pytest

from src.dto.RetryReportExecutionRepositoryDTO import RetryReportExecutionRepositoryDTO


def test_retry_records_attempt_and_delay_without_finished_at():
    dto = RetryReportExecutionRepositoryDTO(uuid4(), uuid4(), "source_unavailable", "Source unavailable", 4)
    assert dto.retry_delay_seconds == 4
    assert "finished_at" not in asdict(dto)


def test_negative_backoff_is_invalid():
    with pytest.raises(ValueError):
        RetryReportExecutionRepositoryDTO(uuid4(), uuid4(), "source_unavailable", "Source unavailable", -1)
