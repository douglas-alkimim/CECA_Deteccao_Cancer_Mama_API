from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True)
class CreateWebSessionDriverDTO:
    session_id: UUID
    user_id: str
    token_hash: str
    csrf_hash: str
    created_at: datetime
    last_seen_at: datetime
    idle_expires_at: datetime
    expires_at: datetime

