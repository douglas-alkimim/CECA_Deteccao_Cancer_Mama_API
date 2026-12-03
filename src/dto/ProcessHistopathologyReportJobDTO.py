from dataclasses import dataclass
from uuid import UUID


@dataclass
class ProcessHistopathologyReportJobDTO:
    laudo_id: str

    def __post_init__(self) -> None:
        if not isinstance(self.laudo_id, str):
            raise ValueError("Job report ID must be a UUID string")
        try:
            UUID(self.laudo_id)
        except ValueError:
            raise ValueError("Job report ID must be a UUID string") from None

    def toDict(self) -> dict:
        return {"laudo_id": self.laudo_id}

    @classmethod
    def fromDict(cls, data: dict) -> "ProcessHistopathologyReportJobDTO":
        if not isinstance(data, dict) or set(data) != {"laudo_id"}:
            raise ValueError("Job payload must contain only laudo_id")
        return cls(laudo_id=data["laudo_id"])
