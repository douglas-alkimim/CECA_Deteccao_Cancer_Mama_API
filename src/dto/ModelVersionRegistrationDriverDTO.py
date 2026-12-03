from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal
import re


@dataclass(frozen=True)
class ModelVersionRegistrationDriverDTO:
    """Safe registry metadata, without checkpoint paths or provider credentials."""

    version: str
    type: Literal["classification", "llm"]
    name: str
    is_active: bool = True
    model_snapshot: dict[str, Any] | None = None
    config_hash: str | None = None
    worker_id: str | None = None
    heartbeat_at: datetime | None = None

    def __post_init__(self) -> None:
        if self.type not in {"classification", "llm"} or not self.version.strip() or len(self.version) > 64 or not self.name.strip():
            raise ValueError("Invalid logical model version registration")
        if self.config_hash is not None and re.fullmatch(r"[0-9a-f]{64}", self.config_hash) is None:
            raise ValueError("Configuration hash must be SHA-256")
        if self.heartbeat_at is not None and self.heartbeat_at.utcoffset() is None:
            raise ValueError("Heartbeat must be timezone-aware")
