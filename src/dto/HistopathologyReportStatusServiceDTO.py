from dataclasses import dataclass


@dataclass
class HistopathologyReportStatusServiceDTO:
    laudo_id: str
    status: str
    stage: str | None
    progress: int | None
