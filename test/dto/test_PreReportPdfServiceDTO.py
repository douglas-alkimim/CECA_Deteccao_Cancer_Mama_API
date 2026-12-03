from dataclasses import asdict

from src.dto.PreReportPdfServiceDTO import PreReportPdfServiceDTO


def test_pdf_service_dto_preserves_binary_content_and_download_name():
    content = b"%PDF-synthetic"
    dto = PreReportPdfServiceDTO(content, "pre-report.pdf")

    assert asdict(dto) == {"content": content, "filename": "pre-report.pdf"}
    assert isinstance(dto.content, bytes)
