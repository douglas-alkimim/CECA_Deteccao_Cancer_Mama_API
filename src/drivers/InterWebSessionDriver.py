from abc import ABC, abstractmethod
from datetime import datetime
from uuid import UUID

from src.dto.CreateWebSessionDriverDTO import CreateWebSessionDriverDTO
from src.dto.DemoUserCredentialDriverDTO import DemoUserCredentialDriverDTO
from src.dto.WebSessionDriverDTO import WebSessionDriverDTO


class InterWebSessionDriver(ABC):
    @abstractmethod
    def findDemoUserByLogin(self, login: str) -> DemoUserCredentialDriverDTO | None: ...

    @abstractmethod
    def updateDemoPasswordHash(self, user_id: str, password_hash: str) -> None: ...

    @abstractmethod
    def upsertDemoUser(self, login: str, name: str, image_base_url: str, password_hash: str) -> str: ...

    @abstractmethod
    def createWebSession(self, dto: CreateWebSessionDriverDTO) -> None: ...

    @abstractmethod
    def findWebSession(self, token_hash: str) -> WebSessionDriverDTO | None: ...

    @abstractmethod
    def touchWebSession(self, session_id: UUID, last_seen_at: datetime, idle_expires_at: datetime) -> bool: ...

    @abstractmethod
    def revokeWebSession(self, session_id: UUID, revoked_at: datetime) -> None: ...

    @abstractmethod
    def revokeUserWebSessions(self, user_id: str, revoked_at: datetime) -> None: ...

