from src.dto.AdminCreateTokenDTO import AdminCreateTokenDTO
from src.dto.AdminCreateUserDTO import AdminCreateUserDTO
from src.services.AdminUserManagementService import AdminUserManagementService


class AdminUserManagementController:
    def __init__(self, service: AdminUserManagementService) -> None:
        self._service = service

    def createUser(self, body: dict, actor_user_id: str | None) -> dict:
        dto = AdminCreateUserDTO(
            name=str(body.get("name", "")),
            image_base_url=str(body.get("image_base_url", "")),
        )
        user = self._service.createUser(dto, actor_user_id=actor_user_id)
        return {
            "id": user.id,
            "name": user.name,
            "image_base_url": user.image_base_url,
            "is_active": user.is_active,
        }

    def deleteUser(self, user_id: str, actor_user_id: str | None) -> None:
        self._service.deleteUser(user_id, actor_user_id=actor_user_id)

    def listUsers(self) -> list[dict]:
        return [
            {
                "id": u.id,
                "name": u.name,
                "image_base_url": u.image_base_url,
                "is_active": u.is_active,
            }
            for u in self._service.listUsers()
        ]

    def createToken(self, body: dict, actor_user_id: str | None) -> dict:
        dto = AdminCreateTokenDTO(
            user_id=str(body.get("user_id", "")),
            label=str(body["label"]) if body.get("label") is not None else None,
        )
        token = self._service.createToken(dto, actor_user_id=actor_user_id)
        return {
            "id": token.id,
            "user_id": token.user_id,
            "label": token.label,
            "token": token.token,
        }

    def revokeToken(self, token_id: str, actor_user_id: str | None) -> None:
        self._service.revokeToken(token_id, actor_user_id=actor_user_id)

    def listTokens(self, user_id: str | None = None) -> list[dict]:
        return [
            {
                "id": t.id,
                "user_id": t.user_id,
                "label": t.label,
                "is_active": t.is_active,
            }
            for t in self._service.listTokens(user_id=user_id)
        ]
