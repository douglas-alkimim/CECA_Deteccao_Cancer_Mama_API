import pytest
from uuid import UUID

from src.dto.ProcessHistopathologyReportJobDTO import ProcessHistopathologyReportJobDTO


def test_job_roundtrip_contains_only_report_id():
    report_id = "46e9ee50-80c8-4a80-a93c-d5c6957ecee6"
    dto = ProcessHistopathologyReportJobDTO.fromDict({"laudo_id": report_id})
    assert dto.toDict() == {"laudo_id": report_id}
    assert UUID(dto.toDict()["laudo_id"]).version == 4


@pytest.mark.parametrize("report_id", ["synthetic-report", "", None, 42])
def test_job_requires_uuid_report_id_without_coercing_other_values(report_id):
    with pytest.raises((TypeError, ValueError)):
        ProcessHistopathologyReportJobDTO.fromDict({"laudo_id": report_id})


@pytest.mark.parametrize("extra", ["image_base64", "model_snapshot", "correlation_id", "patient_context"])
def test_job_rejects_extra_transport_data(extra):
    with pytest.raises(ValueError):
        ProcessHistopathologyReportJobDTO.fromDict({"laudo_id": "synthetic-report", extra: "SENTINEL"})
