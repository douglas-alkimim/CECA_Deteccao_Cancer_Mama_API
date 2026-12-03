from dataclasses import dataclass
from typing import Any
from uuid import UUID


@dataclass
class InsertHistopathologyReportRepositoryDTO:
    id: UUID
    owner_id: str
    image_id: int | None
    status: str
    payload: dict[str, Any]
    patient_context: dict[str, Any] | None
    model_versions: dict[str, str]
    format: str
    image_source: str = "remote_image_id"
    model_snapshot: dict[str, Any] | None = None
    correlation_id: str | None = None
    web_session_id: str | None = None
