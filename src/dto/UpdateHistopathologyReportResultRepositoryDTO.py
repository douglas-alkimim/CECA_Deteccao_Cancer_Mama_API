from dataclasses import dataclass
from typing import Any
from uuid import UUID


@dataclass
class UpdateHistopathologyReportResultRepositoryDTO:
    laudo_id: UUID
    classification: str
    confidence: float
    heatmap_base64: str | None
    input_image_base64: str | None
    report: str
    status: str
    classification_label: str | None = None
    binary_classification: str | None = None
    class_scores: dict[str, float] | None = None
    binary_scores: dict[str, float] | None = None
    heatmap_features: dict[str, Any] | None = None
    model_snapshot: dict[str, Any] | None = None
    report_generation: dict[str, Any] | None = None
    attempt_id: UUID | None = None
    route: str | None = None
    final_class: str | None = None
    branch_scores: dict[str, float] | None = None
    binary_heatmap_base64: str | None = None
    binary_heatmap_features: dict[str, Any] | None = None
    bundle_id: str | None = None
