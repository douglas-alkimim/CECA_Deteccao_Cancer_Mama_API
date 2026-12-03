from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID


@dataclass
class HistopathologyReportModel:
    id: UUID | None = None
    owner_id: str = ""
    image_id: int | None = None
    image_source: str = "remote_image_id"
    web_session_id: str | None = None
    status: str = "proc"
    classification: str | None = None
    confidence: float | None = None
    report: str | None = None
    heatmap_base64: str | None = None
    heatmap_storage_ref: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)
    patient_context: dict[str, Any] | None = None
    model_versions: dict[str, str] = field(default_factory=dict)
    format: str = "default"
    error_code: str | None = None
    error_message: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    finished_at: datetime | None = None
