from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass
class ModelVersionModel:
    id: UUID | None = None
    name: str = ""
    version: str = ""
    type: str = ""
    is_active: bool = True
    metadata: dict | None = None
    created_at: datetime | None = None
