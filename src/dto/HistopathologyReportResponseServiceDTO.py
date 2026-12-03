from dataclasses import dataclass
from typing import Any


@dataclass
class HistopathologyReportResponseServiceDTO:
    laudo_id: str
    status: str
    classification: str | None
    confidence: float | None
    heatmap_base64: str | None
    input_image_base64: str | None
    report: str | None
    model_versions: dict[str, str] | None
    format: str | None
    created_at: str | None
    finished_at: str | None
    error: dict[str, Any] | None
    classification_label: str | None = None
    binary_classification: str | None = None
    class_scores: dict[str, float] | None = None
    binary_scores: dict[str, float] | None = None
    heatmap_features: dict[str, Any] | None = None
    report_generation: dict[str, Any] | None = None
    route: str | None = None
    final_class: str | None = None
    branch_scores: dict[str, float] | None = None
    binary_heatmap_base64: str | None = None
    binary_heatmap_features: dict[str, Any] | None = None
    bundle_id: str | None = None
