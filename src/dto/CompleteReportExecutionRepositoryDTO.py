from dataclasses import dataclass
from uuid import UUID

from src.dto.InsertInferenceResultRepositoryDTO import InsertInferenceResultRepositoryDTO
from src.dto.UpdateHistopathologyReportResultRepositoryDTO import UpdateHistopathologyReportResultRepositoryDTO


@dataclass(frozen=True)
class CompleteReportExecutionRepositoryDTO:
    """One atomic write; scores/features remain canonical only in result."""

    attempt_id: UUID
    result: UpdateHistopathologyReportResultRepositoryDTO
    inference: InsertInferenceResultRepositoryDTO

    def __post_init__(self) -> None:
        if self.result.laudo_id != self.inference.report_id:
            raise ValueError("Completion records must refer to the same report")
        for attempt in (self.result.attempt_id, self.inference.attempt_id):
            if attempt is not None and attempt != self.attempt_id:
                raise ValueError("Completion records must refer to the same attempt")
