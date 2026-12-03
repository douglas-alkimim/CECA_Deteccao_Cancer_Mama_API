from dataclasses import asdict

import pytest

from src.dto.TelemetryEventDriverDTO import TelemetryEventDriverDTO


def test_event_has_safe_internal_correlation_without_clinical_fields():
    dto = TelemetryEventDriverDTO("report.generated", correlation_id="synthetic-correlation", provider_effective="template", fallback=True)
    assert asdict(dto)["correlation_id"] == "synthetic-correlation"
    assert "classification" not in asdict(dto) and "report" not in asdict(dto)


def test_event_does_not_accept_arbitrary_metadata():
    with pytest.raises(TypeError):
        TelemetryEventDriverDTO("report.generated", metadata={"patient": "SENTINEL"})
