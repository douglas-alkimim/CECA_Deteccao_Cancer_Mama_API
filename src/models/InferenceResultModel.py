from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID


@dataclass
class InferenceResultModel:
    id: UUID | None = None
    report_id: UUID | None = None
    model_version: str = ""
    classification: str = ""
    confidence: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)
    inference_duration_ms: int | None = None
    heatmap_storage_ref: str | None = None
    created_at: datetime | None = None
