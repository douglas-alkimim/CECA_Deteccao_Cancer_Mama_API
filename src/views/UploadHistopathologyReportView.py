from src.controllers.CreateUploadedHistopathologyReportController import CreateUploadedHistopathologyReportController
from src.dto.AuthContextDTO import AuthContextDTO
from src.dto.CreateHistopathologyReportResponseViewDTO import CreateHistopathologyReportResponseViewDTO
from src.dto.UploadHistopathologyReportViewDTO import UploadHistopathologyReportViewDTO
from src.errors.DomainValidationError import DomainValidationError


class UploadHistopathologyReportView:
    def __init__(self, controller: CreateUploadedHistopathologyReportController) -> None:
        self._controller = controller

    async def post(self, upload, auth: AuthContextDTO, *, format: str, llm_version: str,
                   pre_diagnosis_version: str, correlation_id: str | None = None,
                   trace_context=None) -> tuple[int, dict]:
        chunks: list[bytes] = []
        total = 0
        while True:
            chunk = await upload.read(1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > self._controller.maxUploadBytes:
                raise DomainValidationError("upload_too_large", "Upload is too large")
            chunks.append(chunk)
        result = self._controller.execute(UploadHistopathologyReportViewDTO(
            content=b"".join(chunks), content_type=upload.content_type or "",
            format=format, llm_version=llm_version,
            pre_diagnosis_version=pre_diagnosis_version,
        ), auth.owner_id, correlation_id=correlation_id, trace_context=trace_context,
            web_session_id=auth.web_session_id)
        response = CreateHistopathologyReportResponseViewDTO(
            laudo_id=result.laudo_id, status=result.status,
            model=result.model_versions, format=result.format,
        )
        return 202, response.toDict()

