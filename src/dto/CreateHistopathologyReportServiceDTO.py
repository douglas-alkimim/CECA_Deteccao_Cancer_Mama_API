from dataclasses import dataclass
from typing import Any
from src.dto.TraceContextDTO import TraceContextDTO


@dataclass
class CreateHistopathologyReportServiceDTO:
    owner_id: str
    image_id: int | None
    llm_version: str
    pre_diagnosis_version: str
    format: str
    patient_context: dict[str, Any] | None
    payload: dict[str, Any]
    correlation_id: str | None = None
    trace_context: TraceContextDTO | None = None
    image_source: str = "remote_image_id"
    web_session_id: str | None = None
