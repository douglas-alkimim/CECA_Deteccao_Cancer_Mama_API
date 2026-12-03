from dataclasses import dataclass
from uuid import UUID


@dataclass
class UpdateHistopathologyReportErrorRepositoryDTO:
    laudo_id: UUID
    status: str
    error_code: str
    error_message: str
    attempt_id: UUID | None = None
