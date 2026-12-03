from dataclasses import dataclass
from typing import Any


@dataclass
class InsertAuditLogRepositoryDTO:
    actor_user_id: str | None
    action: str
    target_type: str
    target_id: str
    details: dict[str, Any] | None = None
