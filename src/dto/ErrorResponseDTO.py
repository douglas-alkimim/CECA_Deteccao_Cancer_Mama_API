from dataclasses import dataclass
from typing import Any


@dataclass
class ErrorResponseDTO:
    code: str
    message: str
    correlation_id: str
    details: dict[str, Any] | None = None

    def toDict(self) -> dict:
        return {
            "code": self.code,
            "message": self.message,
            "details": self.details or {},
            "correlation_id": self.correlation_id,
        }
