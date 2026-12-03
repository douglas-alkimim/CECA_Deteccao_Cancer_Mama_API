from src.dto.HistopathologyReportStatusViewDTO import HistopathologyReportStatusViewDTO


def test_status_view_serializes_real_stage_and_nullable_progress():
    dto = HistopathologyReportStatusViewDTO("report-id", "proc", "running_inference")

    assert dto.toDict() == {
        "laudo_id": "report-id", "status": "proc", "stage": "running_inference", "progress": None,
    }
    assert "patient_context" not in dto.toDict() and "payload" not in dto.toDict()
