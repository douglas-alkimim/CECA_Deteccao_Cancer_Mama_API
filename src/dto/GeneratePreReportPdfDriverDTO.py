from dataclasses import dataclass
from typing import Any


@dataclass
class GeneratePreReportPdfDriverDTO:
    laudo_id: str
    classification: str
    input_image_base64: str
    heatmap_base64: str
    confidence: float | None = None
    classification_label: str | None = None
    binary_classification: str | None = None
    class_scores: dict[str, float] | None = None
    binary_scores: dict[str, float] | None = None
    report: str | None = None
    report_generation: dict[str, Any] | None = None
    route: str | None = None
    final_class: str | None = None
    branch_scores: dict[str, float] | None = None
    binary_heatmap_base64: str | None = None
    binary_heatmap_features: dict[str, Any] | None = None
    heatmap_features: dict[str, Any] | None = None
    bundle_id: str | None = None
