import base64
import io
from unittest.mock import Mock

import pytest
from PIL import Image

from src.drivers.ImpleMockInferenceDriver import ImpleMockInferenceDriver
from src.drivers.ImplePillowImageNormalizationDriver import ImplePillowImageNormalizationDriver
from src.drivers.ImpleReportLabPreReportPdfDriver import ImpleReportLabPreReportPdfDriver
from src.dto.GeneratePreReportPdfDriverDTO import GeneratePreReportPdfDriverDTO
from src.dto.NormalizeImageDriverDTO import NormalizeImageDriverDTO
from src.services.RunHistopathologyInferenceService import RunHistopathologyInferenceService
from test.services.processing_fixtures import reportRow


@pytest.mark.parametrize(("format_name", "content_type"), [("PNG", "image/png"), ("JPEG", "image/jpeg")])
def test_normalized_upload_reaches_worker_and_generates_pdf_for_png_and_jpeg(format_name, content_type):
    source = io.BytesIO()
    Image.new("RGB", (32, 24), "navy").save(source, format=format_name)
    normalized = ImplePillowImageNormalizationDriver().normalizeImage(
        NormalizeImageDriverDTO(source.getvalue(), content_type, 40_000_000, 12_000)
    )
    row = reportRow(legacy=True, snapshot=False)
    row.image_id = None
    row.image_source = "uploaded_image"
    row.payload = {"input_image_base64": base64.b64encode(normalized.content).decode("ascii")}
    image_storage = Mock()
    inference_registry = Mock()
    inference_registry.resolveInferenceDriver.return_value = ImpleMockInferenceDriver()
    textual_registry = Mock()

    prediction = RunHistopathologyInferenceService(
        image_storage, inference_registry, textual_registry
    ).runInference(row, Mock())
    pdf = ImpleReportLabPreReportPdfDriver().generatePdf(GeneratePreReportPdfDriverDTO(
        laudo_id=str(row.id), classification=prediction.classification,
        input_image_base64=prediction.input_image_base64,
        heatmap_base64=prediction.heatmap_base64,
    ))

    image_storage.resolveImagePath.assert_not_called()
    assert base64.b64decode(prediction.input_image_base64) == normalized.content
    assert pdf.startswith(b"%PDF-")
    # ReportLab may deduplicate identical original/mock heatmap bytes into one XObject.
    assert pdf.count(b"/Subtype /Image") >= 1
