import pytest
from pydantic import ValidationError

from src.dto.TelemetryMetricDriverDTO import TelemetryMetricDriverDTO


def test_metric_has_limited_dimensions_and_finite_value():
    dto = TelemetryMetricDriverDTO(name="inference_duration_ms", value=12.0, labels={"version": "synthetic-v1"})
    assert dto.model_dump()["labels"] == {"version": "synthetic-v1"}


@pytest.mark.parametrize("changes", [{"labels": {"laudo_id": "SENTINEL"}}, {"value": float("inf")}, {"metadata": {"patient": "SENTINEL"}}])
def test_metric_rejects_identifiers_and_arbitrary_fields(changes):
    with pytest.raises(ValidationError):
        TelemetryMetricDriverDTO(**{**{"name": "inference_duration_ms", "value": 12.0}, **changes})
