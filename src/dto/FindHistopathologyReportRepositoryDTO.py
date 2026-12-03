from dataclasses import dataclass
from uuid import UUID


@dataclass
class FindHistopathologyReportRepositoryDTO:
    laudo_id: UUID
