from abc import ABC, abstractmethod
from uuid import UUID

from src.dto.FindHistopathologyReportRepositoryDTO import (
    FindHistopathologyReportRepositoryDTO,
)
from src.dto.HistopathologyReportRepositoryResultDTO import (
    HistopathologyReportRepositoryResultDTO,
)
from src.dto.InsertHistopathologyReportRepositoryDTO import (
    InsertHistopathologyReportRepositoryDTO,
)
from src.dto.InsertInferenceResultRepositoryDTO import (
    InsertInferenceResultRepositoryDTO,
)
from src.dto.InsertAuditLogRepositoryDTO import InsertAuditLogRepositoryDTO
from src.dto.ModelVersionExistsDriverDTO import ModelVersionExistsDriverDTO
from src.dto.AppUserDTO import AppUserDTO
from src.dto.AppTokenDTO import AppTokenDTO
from src.dto.AppTokenIssuedDTO import AppTokenIssuedDTO
from src.dto.AuthTokenLookupDTO import AuthTokenLookupDTO
from src.dto.UpdateHistopathologyReportErrorRepositoryDTO import (
    UpdateHistopathologyReportErrorRepositoryDTO,
)
from src.dto.UpdateHistopathologyReportResultRepositoryDTO import (
    UpdateHistopathologyReportResultRepositoryDTO,
)
from src.dto.UpdateHistopathologyReportStatusRepositoryDTO import (
    UpdateHistopathologyReportStatusRepositoryDTO,
)


class InterHistopathologyReportDriver(ABC):
    """Legacy query/admin contract, retained until execution integration.

    New processing uses InterReportExecutionDriver.completeReport for atomic
    conclusion rather than separate insertInferenceResult/updateResult calls.
    Auth/token methods preserve their current opaque/dev-token semantics.
    """

    @abstractmethod
    def insertReport(
        self, dto: InsertHistopathologyReportRepositoryDTO
    ) -> None:
        """Commit the new report and its creation audit together before publication."""
        ...

    @abstractmethod
    def confirmReportPublication(self, laudo_id: UUID) -> bool:
        """Confirm a pending publication before returning HTTP 202."""
        ...

    @abstractmethod
    def failReportPublication(self, laudo_id: UUID) -> bool:
        """Fail a pending publication atomically without overwriting active work."""
        ...

    @abstractmethod
    def findReport(
        self, dto: FindHistopathologyReportRepositoryDTO
    ) -> HistopathologyReportRepositoryResultDTO | None: ...

    @abstractmethod
    def updateStatus(
        self, dto: UpdateHistopathologyReportStatusRepositoryDTO
    ) -> None: ...

    @abstractmethod
    def updateResult(
        self, dto: UpdateHistopathologyReportResultRepositoryDTO
    ) -> None: ...

    @abstractmethod
    def updateError(
        self, dto: UpdateHistopathologyReportErrorRepositoryDTO
    ) -> None: ...

    @abstractmethod
    def insertInferenceResult(
        self, dto: InsertInferenceResultRepositoryDTO
    ) -> None: ...

    @abstractmethod
    def modelVersionExists(self, dto: ModelVersionExistsDriverDTO) -> bool: ...

    @abstractmethod
    def imageExists(self, image_id: int) -> bool: ...

    @abstractmethod
    def createAppUser(self, name: str, image_base_url: str) -> AppUserDTO: ...

    @abstractmethod
    def deleteAppUser(self, user_id: str) -> None: ...

    @abstractmethod
    def listAppUsers(self) -> list[AppUserDTO]: ...

    @abstractmethod
    def createAppToken(self, user_id: str, label: str | None) -> AppTokenIssuedDTO: ...

    @abstractmethod
    def revokeAppToken(self, token_id: str) -> None: ...

    @abstractmethod
    def listAppTokens(self, user_id: str | None = None) -> list[AppTokenDTO]: ...

    @abstractmethod
    def findUserByToken(self, raw_token: str) -> AuthTokenLookupDTO | None: ...

    @abstractmethod
    def resolveUserImageBaseUrl(self, user_id: str) -> str | None: ...

    @abstractmethod
    def insertAuditLog(self, dto: InsertAuditLogRepositoryDTO) -> None: ...
