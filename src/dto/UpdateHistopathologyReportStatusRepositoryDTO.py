from dataclasses import dataclass
from uuid import UUID


@dataclass
class UpdateHistopathologyReportStatusRepositoryDTO:
    laudo_id: UUID
    status: str
    attempt_id: UUID | None = None
