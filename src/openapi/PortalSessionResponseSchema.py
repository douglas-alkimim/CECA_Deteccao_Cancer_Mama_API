from pydantic import BaseModel


class PortalSessionResponseSchema(BaseModel):
    authenticated: bool = True
    user: dict[str, str]
    csrf_token: str
    expires_at: str

