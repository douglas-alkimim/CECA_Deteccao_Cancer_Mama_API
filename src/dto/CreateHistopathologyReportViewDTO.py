from dataclasses import dataclass
from typing import Any

from src.dto.ModelVersionViewDTO import ModelVersionViewDTO


@dataclass
class CreateHistopathologyReportViewDTO:
    image_id: int
    model: ModelVersionViewDTO
    format: str = "default"
    patient_context: dict[str, Any] | None = None

    @classmethod
    def fromDict(cls, data: dict) -> "CreateHistopathologyReportViewDTO":
        return cls(
            image_id=int(data["image_id"]),
            model=ModelVersionViewDTO.fromDict(data),
            format=data.get("format") or "default",
            patient_context=data.get("patient_context"),
        )
