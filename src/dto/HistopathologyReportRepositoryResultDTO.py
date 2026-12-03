from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID


@dataclass
class HistopathologyReportRepositoryResultDTO:
    id: UUID
    owner_id: str
    image_id: int | None
    status: str
    classification: str | None
    confidence: float | None
    report: str | None
    heatmap_base64: str | None
    payload: dict[str, Any]
    patient_context: dict[str, Any] | None
    model_versions: dict[str, str]
    format: str
    error_code: str | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime
    finished_at: datetime | None
    classification_label: str | None = None
    binary_classification: str | None = None
    class_scores: dict[str, float] | None = None
    binary_scores: dict[str, float] | None = None
    heatmap_features: dict[str, Any] | None = None
    model_snapshot: dict[str, Any] | None = None
    report_generation: dict[str, Any] | None = None
    correlation_id: str | None = None
    attempt_id: UUID | None = None
    attempt_count: int = 0
    lease_expires_at: datetime | None = None
    heartbeat_at: datetime | None = None
    next_retry_at: datetime | None = None
    route: str | None = None
    final_class: str | None = None
    branch_scores: dict[str, float] | None = None
    binary_heatmap_base64: str | None = None
    binary_heatmap_features: dict[str, Any] | None = None
    bundle_id: str | None = None
    image_source: str = "remote_image_id"
