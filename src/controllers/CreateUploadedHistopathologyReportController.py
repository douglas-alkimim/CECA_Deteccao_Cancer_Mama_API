import base64

from src.dto.CreateHistopathologyReportServiceDTO import CreateHistopathologyReportServiceDTO
from src.dto.UploadHistopathologyReportViewDTO import UploadHistopathologyReportViewDTO
from src.services.CreateHistopathologyReportService import CreateHistopathologyReportService
from src.services.ImageNormalizationService import ImageNormalizationService


class CreateUploadedHistopathologyReportController:
    def __init__(self, normalization_service: ImageNormalizationService,
                 creation_service: CreateHistopathologyReportService) -> None:
        self._normalization = normalization_service
        self._creation = creation_service

    @property
    def maxUploadBytes(self) -> int:
        return self._normalization.max_bytes

    def execute(self, dto: UploadHistopathologyReportViewDTO, owner_id: str,
                correlation_id: str | None = None, trace_context=None,
                web_session_id: str | None = None):
        image = self._normalization.normalizeImage(dto.content, dto.content_type)
        payload = {
            "format": dto.format,
            "model": {"llm_version": dto.llm_version,
                      "pre_diagnosis_version": dto.pre_diagnosis_version},
            "image_source": "uploaded_image",
            "input_image_base64": base64.b64encode(image.content).decode("ascii"),
            "input_image_sha256": image.sha256,
            "input_image_content_type": image.content_type,
            "input_image_width": image.width,
            "input_image_height": image.height,
        }
        return self._creation.createReport(CreateHistopathologyReportServiceDTO(
            owner_id=owner_id, image_id=None, image_source="uploaded_image",
            llm_version=dto.llm_version, pre_diagnosis_version=dto.pre_diagnosis_version,
            format=dto.format, patient_context=None, payload=payload,
            correlation_id=correlation_id, trace_context=trace_context,
            web_session_id=web_session_id,
        ))

