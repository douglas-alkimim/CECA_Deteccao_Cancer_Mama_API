from pydantic import BaseModel, ConfigDict, Field


class PortalLoginRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")
    login: str = Field(min_length=3, max_length=128)
    password: str = Field(min_length=1, max_length=1024)

