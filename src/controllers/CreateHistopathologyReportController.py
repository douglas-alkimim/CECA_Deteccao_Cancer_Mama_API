from src.dto.CreateHistopathologyReportResponseServiceDTO import (
    CreateHistopathologyReportResponseServiceDTO,
)
from src.dto.CreateHistopathologyReportServiceDTO import (
    CreateHistopathologyReportServiceDTO,
)
from src.dto.CreateHistopathologyReportViewDTO import CreateHistopathologyReportViewDTO
from src.services.CreateHistopathologyReportService import (
    CreateHistopathologyReportService,
)
from contextlib import nullcontext


class CreateHistopathologyReportController:
    def __init__(self, service: CreateHistopathologyReportService, tracing=None) -> None:
        self._service = service
        self._tracing = tracing

    def execute(
        self, view_dto: CreateHistopathologyReportViewDTO, owner_id: str, correlation_id: str | None = None, trace_context=None
    ) -> CreateHistopathologyReportResponseServiceDTO:
        with self._tracing.span("report.create.controller", parent=trace_context) if self._tracing else nullcontext(trace_context) as context:
            return self._execute(view_dto, owner_id, correlation_id, context)

    def _execute(self, view_dto, owner_id, correlation_id, trace_context):
        service_dto = CreateHistopathologyReportServiceDTO(
            owner_id=owner_id,
            image_id=view_dto.image_id,
            llm_version=view_dto.model.llm_version,
            pre_diagnosis_version=view_dto.model.pre_diagnosis_version,
            format=view_dto.format,
            patient_context=view_dto.patient_context,
            correlation_id=correlation_id,
            trace_context=trace_context,
            payload={
                "format": view_dto.format,
                "image_id": view_dto.image_id,
                "model": view_dto.model.toDict(),
                "patient_context": view_dto.patient_context,
            },
        )
        return self._service.createReport(service_dto)
