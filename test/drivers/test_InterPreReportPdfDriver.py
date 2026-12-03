import pytest
from src.drivers.InterPreReportPdfDriver import InterPreReportPdfDriver


def test_pdf_driver_requires_implementation():
    with pytest.raises(TypeError):
        InterPreReportPdfDriver()
    assert InterPreReportPdfDriver.__abstractmethods__ == {"generatePdf"}
