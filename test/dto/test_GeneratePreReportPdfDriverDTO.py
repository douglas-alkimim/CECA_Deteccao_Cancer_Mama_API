from dataclasses import asdict

from src.dto.GeneratePreReportPdfDriverDTO import GeneratePreReportPdfDriverDTO


def test_pdf_legacy_constructor_and_persisted_text(provenance):
    dto = GeneratePreReportPdfDriverDTO("synthetic-report", "cancer", "original", "map")
    assert dto.report is None and dto.binary_classification is None
    dto.report = "Texto persistido"
    dto.report_generation = provenance
    assert asdict(dto)["report"] == "Texto persistido"
    assert asdict(dto)["input_image_base64"] == "original"
    assert "patient_context" not in asdict(dto)
