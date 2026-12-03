from dataclasses import dataclass


@dataclass
class CreateHistopathologyReportResponseViewDTO:
    laudo_id: str
    status: str
    model: dict
    format: str

    def toDict(self) -> dict:
        return {
            "laudo_id": self.laudo_id,
            "status": self.status,
            "model": self.model,
            "format": self.format,
        }
