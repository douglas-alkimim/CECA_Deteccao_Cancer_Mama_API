from dataclasses import dataclass
from typing import Any
from uuid import UUID


@dataclass
class InsertInferenceResultRepositoryDTO:
    id: UUID
    report_id: UUID
    model_version: str
    classification: str
    confidence: float
    metadata: dict[str, Any]
    inference_duration_ms: int
    attempt_id: UUID | None = None
