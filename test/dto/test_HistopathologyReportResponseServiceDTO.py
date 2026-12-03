from dataclasses import asdict

from src.dto.HistopathologyReportResponseServiceDTO import HistopathologyReportResponseServiceDTO


def test_service_response_preserves_legacy_and_new_data(provenance):
    dto = HistopathologyReportResponseServiceDTO("synthetic-report", "finish", "cancer", 0.982, "map", "image", "Texto", None, None, None, None, None)
    assert dto.report_generation is None
    dto.report_generation = provenance
    assert asdict(dto)["report_generation"] == provenance
    assert "payload" not in asdict(dto) and "model_snapshot" not in asdict(dto)
