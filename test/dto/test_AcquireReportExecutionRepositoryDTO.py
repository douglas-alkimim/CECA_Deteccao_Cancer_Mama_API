from dataclasses import FrozenInstanceError
from uuid import uuid4

import pytest

from src.dto.AcquireReportExecutionRepositoryDTO import AcquireReportExecutionRepositoryDTO


def test_claim_uses_lease_duration_and_persistent_attempt_limit():
    dto = AcquireReportExecutionRepositoryDTO(uuid4(), "synthetic-worker", 60)
    assert dto.max_attempts == 3
    with pytest.raises(FrozenInstanceError):
        dto.max_attempts = 4


@pytest.mark.parametrize("lease,attempts", [(0, 3), (60, 0), (-1, 3)])
def test_claim_rejects_invalid_operational_limits(lease, attempts):
    with pytest.raises(ValueError):
        AcquireReportExecutionRepositoryDTO(uuid4(), "synthetic-worker", lease, attempts)
