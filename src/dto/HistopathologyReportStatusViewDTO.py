from dataclasses import dataclass


@dataclass
class HistopathologyReportStatusViewDTO:
    laudo_id: str
    status: str
    stage: str | None = None
    progress: int | None = None

    def toDict(self) -> dict:
        return {
            "laudo_id": self.laudo_id,
            "status": self.status,
            "stage": self.stage,
            "progress": self.progress,
        }
