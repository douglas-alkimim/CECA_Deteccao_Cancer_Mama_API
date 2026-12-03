from uuid import uuid4

import pytest

from src.dto.RenewReportExecutionLeaseRepositoryDTO import RenewReportExecutionLeaseRepositoryDTO


def test_renewal_binds_duration_to_attempt():
    attempt = uuid4()
    dto = RenewReportExecutionLeaseRepositoryDTO(uuid4(), attempt, 60)
    assert dto.attempt_id == attempt and dto.lease_seconds == 60


def test_renewal_rejects_nonpositive_duration():
    with pytest.raises(ValueError):
        RenewReportExecutionLeaseRepositoryDTO(uuid4(), uuid4(), 0)
