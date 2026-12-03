from dataclasses import dataclass
from typing import Any

from src.dto.ReportGenerationDriverDTO import ReportGenerationDriverDTO


@dataclass
class HistopathologyReportResponseViewDTO:
    laudo_id: str
    status: str
    classification: str | None = None
    confidence: float | None = None
    heatmap_base64: str | None = None
    input_image_base64: str | None = None
    report: str | None = None
    model: dict | None = None
    format: str | None = None
    created_at: str | None = None
    finished_at: str | None = None
    error: dict[str, Any] | None = None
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

    def toDict(self) -> dict:
        out: dict[str, Any] = {
            "laudo_id": self.laudo_id,
            "status": self.status,
            "classification": self.classification,
            "confidence": self.confidence,
            "heatmap_base64": self.heatmap_base64,
            "input_image_base64": self.input_image_base64,
            "report": self.report,
            "classification_label": self.classification_label,
            "binary_classification": self.binary_classification,
            "class_scores": self.class_scores,
            "binary_scores": self.binary_scores,
            "heatmap_features": self.heatmap_features,
            "report_generation": (
                ReportGenerationDriverDTO.model_validate(self.report_generation).model_dump(mode="json")
                if self.report_generation is not None else None
            ),
            "route": self.route,
            "final_class": self.final_class,
            "branch_scores": self.branch_scores,
            "binary_heatmap_base64": self.binary_heatmap_base64,
            "binary_heatmap_features": self.binary_heatmap_features,
        }
        if self.model is not None:
            out["model"] = {key: self.model[key] for key in ("pre_diagnosis_version", "llm_version")
                            if key in self.model}
            if self.bundle_id is not None:
                out["model"]["bundle_id"] = self.bundle_id
        if self.format is not None:
            out["format"] = self.format
        if self.created_at is not None:
            out["created_at"] = self.created_at
        if self.finished_at is not None:
            out["finished_at"] = self.finished_at
        if self.error is not None:
            out["error"] = self.error
        return out
