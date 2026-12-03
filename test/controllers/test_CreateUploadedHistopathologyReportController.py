import base64
from unittest.mock import Mock

from src.controllers.CreateUploadedHistopathologyReportController import CreateUploadedHistopathologyReportController
from src.dto.CreateHistopathologyReportResponseServiceDTO import CreateHistopathologyReportResponseServiceDTO
from src.dto.NormalizedImageDriverDTO import NormalizedImageDriverDTO
from src.dto.UploadHistopathologyReportViewDTO import UploadHistopathologyReportViewDTO


def test_normalizes_upload_and_builds_exclusive_uploaded_source_payload():
    normalization = Mock(max_bytes=123)
    normalization.normalizeImage.return_value = NormalizedImageDriverDTO(
        b"normalized", "image/png", "d" * 64, 10, 20
    )
    creation = Mock()
    creation.createReport.return_value = CreateHistopathologyReportResponseServiceDTO(
        "report-id", "proc", {"llm_version": "v2", "pre_diagnosis_version": "model-v3"}, "default"
    )
    controller = CreateUploadedHistopathologyReportController(normalization, creation)
    source = UploadHistopathologyReportViewDTO(b"source", "image/png", "default", "v2", "model-v3")

    result = controller.execute(
        source, "owner-id", "correlation-id",
        web_session_id="11111111-1111-4111-8111-111111111111",
    )

    assert result.laudo_id == "report-id"
    assert controller.maxUploadBytes == 123
    normalization.normalizeImage.assert_called_once_with(b"source", "image/png")
    dto = creation.createReport.call_args.args[0]
    assert (dto.owner_id, dto.image_id, dto.image_source) == ("owner-id", None, "uploaded_image")
    assert base64.b64decode(dto.payload["input_image_base64"]) == b"normalized"
    assert dto.payload["input_image_sha256"] == "d" * 64
    assert dto.payload["input_image_content_type"] == "image/png"
    assert dto.payload["input_image_width"] == 10
    assert dto.payload["input_image_height"] == 20
    assert dto.correlation_id == "correlation-id"
    assert dto.web_session_id == "11111111-1111-4111-8111-111111111111"
