from dataclasses import asdict
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from src.dto.ReportExecutionLeaseDriverDTO import ReportExecutionLeaseDriverDTO


def test_acquired_attempt_has_aware_expiry_and_identity():
    report, attempt = uuid4(), uuid4()
    dto = ReportExecutionLeaseDriverDTO(report, attempt, 1, datetime.now(timezone.utc), "synthetic-worker")
    assert asdict(dto)["attempt_id"] == attempt
    assert dto.laudo_id == report


def test_lease_rejects_naive_expiry():
    with pytest.raises(ValueError):
        ReportExecutionLeaseDriverDTO(uuid4(), uuid4(), 1, datetime(2026, 10, 29), "synthetic-worker")
