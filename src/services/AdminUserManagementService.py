from src.dto.AdminCreateTokenDTO import AdminCreateTokenDTO
from src.dto.AdminCreateUserDTO import AdminCreateUserDTO
from src.dto.AppTokenDTO import AppTokenDTO
from src.dto.AppTokenIssuedDTO import AppTokenIssuedDTO
from src.dto.AppUserDTO import AppUserDTO
from src.dto.InsertAuditLogRepositoryDTO import InsertAuditLogRepositoryDTO
from src.drivers.InterHistopathologyReportDriver import InterHistopathologyReportDriver
from src.errors.DomainValidationError import DomainValidationError
from src.errors.NotFoundError import NotFoundError


class AdminUserManagementService:
    def __init__(self, report_driver: InterHistopathologyReportDriver) -> None:
        self._report_driver = report_driver

    def createUser(
        self, dto: AdminCreateUserDTO, actor_user_id: str | None
    ) -> AppUserDTO:
        if not dto.name.strip():
            raise DomainValidationError("invalid_payload", "name is required")
        if not (dto.image_base_url.startswith("http://") or dto.image_base_url.startswith("https://")):
            raise DomainValidationError(
                "invalid_payload", "image_base_url must start with http:// or https://"
            )
        user = self._report_driver.createAppUser(
            name=dto.name.strip(),
            image_base_url=dto.image_base_url.strip(),
        )
        self._report_driver.insertAuditLog(
            InsertAuditLogRepositoryDTO(
                actor_user_id=actor_user_id,
                action="admin.user.create",
                target_type="user",
                target_id=user.id,
                details={"name": user.name},
            )
        )
        return user

    def deleteUser(self, user_id: str, actor_user_id: str | None) -> None:
        users = self._report_driver.listAppUsers()
        if all(u.id != user_id for u in users):
            raise NotFoundError("user_not_found", "User not found")
        self._report_driver.deleteAppUser(user_id)
        self._report_driver.insertAuditLog(
            InsertAuditLogRepositoryDTO(
                actor_user_id=actor_user_id,
                action="admin.user.delete",
                target_type="user",
                target_id=user_id,
            )
        )

    def listUsers(self) -> list[AppUserDTO]:
        return self._report_driver.listAppUsers()

    def createToken(
        self, dto: AdminCreateTokenDTO, actor_user_id: str | None
    ) -> AppTokenIssuedDTO:
        try:
            issued = self._report_driver.createAppToken(dto.user_id, dto.label)
        except ValueError as exc:
            raise NotFoundError("user_not_found", "User not found") from exc
        self._report_driver.insertAuditLog(
            InsertAuditLogRepositoryDTO(
                actor_user_id=actor_user_id,
                action="admin.token.create",
                target_type="token",
                target_id=issued.id,
                details={"user_id": issued.user_id, "label": issued.label},
            )
        )
        return issued

    def revokeToken(self, token_id: str, actor_user_id: str | None) -> None:
        self._report_driver.revokeAppToken(token_id)
        self._report_driver.insertAuditLog(
            InsertAuditLogRepositoryDTO(
                actor_user_id=actor_user_id,
                action="admin.token.revoke",
                target_type="token",
                target_id=token_id,
            )
        )

    def listTokens(self, user_id: str | None = None) -> list[AppTokenDTO]:
        return self._report_driver.listAppTokens(user_id=user_id)
